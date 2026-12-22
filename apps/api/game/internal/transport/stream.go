package transport

import (
	"bufio"
	"encoding/binary"
	"errors"
	"io"
	"net"
	"net/http"
	"time"
)

// FastAPI와 연결된 전용 소켓이다. 앞의 4바이트는 UTF-8 본문 길이 또는 음수 종료 코드다.
type roomStream struct {
	net.Conn
	buffer *bufio.ReadWriter
}

const streamProtocol = "game-stream-v1"

func openStream(w http.ResponseWriter) (*roomStream, error) {
	conn, buffer, err := http.NewResponseController(w).Hijack()
	if err != nil {
		return nil, err
	}
	stream := &roomStream{conn, buffer}
	conn.SetDeadline(time.Now().Add(5 * time.Second))
	buffer.WriteString("HTTP/1.1 101 Switching Protocols\r\nConnection: Upgrade\r\nUpgrade: " + streamProtocol + "\r\n\r\n")
	if err := buffer.Flush(); err != nil {
		conn.Close()
		return nil, err
	}

	// FastAPI가 외부 연결을 승인하기 전에는 접속 기한을 해제하지 않는다.
	message, err := stream.read(16)
	if err != nil || string(message) != "accepted" {
		conn.Close()
		return nil, errors.New("외부 연결 승인 실패")
	}
	conn.SetDeadline(time.Time{})
	return stream, nil
}

func (s *roomStream) read(limit uint32) ([]byte, error) {
	var header [4]byte
	if _, err := io.ReadFull(s.buffer, header[:]); err != nil {
		return nil, err
	}
	n := binary.BigEndian.Uint32(header[:])
	if n > limit {
		return nil, errors.New("객실 입력 크기 초과")
	}
	data := make([]byte, n)
	_, err := io.ReadFull(s.buffer, data)
	return data, err
}

func (s *roomStream) write(data []byte, closeCode int) error {
	size := len(data)
	if closeCode != 0 {
		size = -closeCode
	}
	var header [4]byte
	binary.BigEndian.PutUint32(header[:], uint32(size))
	s.SetWriteDeadline(time.Now().Add(5 * time.Second))
	s.buffer.Write(header[:])
	s.buffer.Write(data)
	return s.buffer.Flush()
}
