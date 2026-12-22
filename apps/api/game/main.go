package main

import (
	"context"
	"crypto/rand"
	"encoding/hex"
	"errors"
	"fmt"
	"log"
	"net"
	"net/http"
	"os"
	"os/exec"
	"os/signal"
	"path/filepath"
	"syscall"
	"time"

	"haejillyeok/game/internal/games/wordchain"
	"haejillyeok/game/internal/rooms"
	"haejillyeok/game/internal/storage"
	"haejillyeok/game/internal/transport"
)

func env(name, fallback string) string {
	if v := os.Getenv(name); v != "" {
		return v
	}
	return fallback
}

func run() error {
	ctx, cancel := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer cancel()
	key := os.Getenv("JWT_SECRET")
	if key == "" && env("DB_BACKEND", "sqlite") == "sqlite" {
		b := make([]byte, 32)
		rand.Read(b)
		key = hex.EncodeToString(b)
	}
	if len(key) < 32 {
		return errors.New("JWT_SECRET 설정을 확인하세요")
	}
	db, err := storage.Open()
	if err != nil {
		return err
	}
	dict, err := wordchain.Open(env("NOUN_INDEX", "domains/word_chain/nouns.sqlite3"))
	if err != nil {
		return err
	}
	defer dict.Close()
	// Go는 외부 포트를 열지 않는다. 실행마다 전용 디렉터리에 소켓을 만든다.
	dir, err := os.MkdirTemp("", "game-")
	if err != nil {
		return err
	}
	defer os.Remove(dir)
	socket := filepath.Join(dir, "rooms.sock")
	listener, err := net.Listen("unix", socket)
	if err != nil {
		return err
	}
	defer listener.Close()
	m := rooms.New(db, dict)
	defer m.Stop()
	go func() {
		for {
			if err := m.Recover(); err == nil {
				return
			}
			log.Print("활성 객실 조회 실패. 5초 뒤 다시 확인합니다.")
			select {
			case <-ctx.Done():
				return
			case <-time.After(5 * time.Second):
			}
		}
	}()

	server := http.Server{
		Handler:           transport.Handler(m, []byte(key)),
		ReadHeaderTimeout: 10 * time.Second, IdleTimeout: 60 * time.Second,
	}
	result := make(chan error, 1)
	go func() { result <- server.Serve(listener) }()

	app := "accounts:app"
	if os.Getenv("LOAD_KEY") != "" {
		app = "load_api:app"
	}
	args := []string{app, "--host", env("API_HOST", "0.0.0.0"), "--port", env("API_PORT", "8000"),
		"--no-access-log", "--ws", "bootstrap.game_protocol:GameProtocol", "--ws-per-message-deflate", "false", "--ws-max-size", "16384", "--timeout-graceful-shutdown", "10"}
	if os.Getenv("GAME_DEV_RELOAD") == "1" {
		args = append(args, "--reload")
	}
	child := exec.Command(".venv/bin/uvicorn", args...)
	child.Env = append(os.Environ(), "JWT_SECRET="+key, "GAME_OWNER=go", "GAME_SOCKET="+socket)
	child.Stdout = os.Stdout
	child.Stderr = os.Stderr
	if err := child.Start(); err != nil {
		return err
	}
	exited := make(chan error, 1)
	go func() { exited <- child.Wait(); close(exited) }()
	select {
	case err = <-result:
	case err = <-exited:
		err = fmt.Errorf("FastAPI 종료: %v", err)
	case <-ctx.Done():
	}
	// 외부 수신을 먼저 멈추고 진행 중인 요청이 내부 소켓을 사용할 수 있게 둔다.
	child.Process.Signal(syscall.SIGTERM)
	select {
	case <-exited:
	case <-time.After(12 * time.Second):
		child.Process.Kill()
		<-exited
	}
	cancel()
	shutdown, stop := context.WithTimeout(context.Background(), 10*time.Second)
	defer stop()
	if e := server.Shutdown(shutdown); e != nil {
		return e
	}
	return err
}

func main() {
	if err := run(); err != nil {
		log.Fatal(err)
	}
}
