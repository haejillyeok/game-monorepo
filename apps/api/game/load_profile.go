//go:build loadprofile

package main

import (
	"io"
	"log"
	"net"
	"os"
	"runtime/pprof"
)

// 로컬 계측 이미지에서만 빌드한다. 연결부터 종료 요청까지의 CPU 표본을 돌려준다.
func init() {
	if os.Getenv("LOAD_KEY") == "" || os.Getenv("LOAD_PROBE") != "1" {
		return
	}
	listener, err := net.Listen("unix", "/tmp/load-cpu.sock")
	if err != nil {
		log.Fatal(err)
	}
	go func() {
		for {
			conn, err := listener.Accept()
			if err != nil {
				return
			}
			if err := pprof.StartCPUProfile(conn); err != nil {
				conn.Close()
				continue
			}
			io.Copy(io.Discard, conn)
			pprof.StopCPUProfile()
			conn.Close()
		}
	}()
}
