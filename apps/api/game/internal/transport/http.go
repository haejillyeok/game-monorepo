package transport

import (
	"encoding/json"
	"errors"
	"log"
	"net/http"
	"strings"
	"time"

	"haejillyeok/game/internal/rooms"
)

type object = map[string]any

const base = "/api/v1/rooms"

type api struct {
	*rooms.Manager
	tokens *verifier
}

func Handler(m *rooms.Manager, key []byte) http.Handler {
	s := &api{Manager: m, tokens: newVerifier(key)}
	return s.routes()
}

func (s *api) routes() http.Handler {
	mux := http.NewServeMux()
	handle := func(pattern string, op rooms.Operation) {
		mux.HandleFunc(pattern, func(w http.ResponseWriter, r *http.Request) {
			if err := s.handle(w, r, op); err != nil {
				failure(w, err)
			}
		})
	}
	handle("GET "+base, rooms.List)
	handle("POST "+base, rooms.Create)
	handle("POST "+base+"/quick-join", rooms.Quick)
	handle("GET "+base+"/{id}", rooms.Show)
	handle("PATCH "+base+"/{id}", rooms.Configure)
	handle("PUT "+base+"/{id}/ready", rooms.SetReady)
	handle("GET "+base+"/{id}/ws", rooms.Socket)
	for _, op := range []rooms.Operation{rooms.Start, rooms.Join, rooms.Leave, rooms.Rematch, rooms.Submit} {
		handle("POST "+base+"/{id}/"+string(op), op)
	}
	mux.HandleFunc("/", func(w http.ResponseWriter, r *http.Request) {
		// 요청 경로가 있으면 메서드 오류를 구분한다.
		if r.URL.Path == base || strings.HasPrefix(r.URL.Path, base+"/") {
			for _, method := range []string{"GET", "POST", "PUT", "PATCH"} {
				probe := *r
				probe.Method = method
				if _, route := mux.Handler(&probe); route != "/" {
					failure(w, &rooms.Problem{Status: 405, Code: "METHOD_NOT_ALLOWED", Detail: "허용되지 않은 요청 방식입니다."})
					return
				}
			}
		}
		failure(w, &rooms.Problem{Status: 404, Code: "NOT_FOUND", Detail: "요청한 경로를 찾을 수 없습니다."})
	})
	return mux
}

type validation struct{ fields []string }

func (v validation) Error() string { return rooms.ErrInvalid.Code }

func failure(w http.ResponseWriter, err error) {
	var p *rooms.Problem
	var v validation
	if errors.As(err, &v) {
		p = rooms.ErrInvalid
	} else if !errors.As(err, &p) {
		log.Printf("객실 처리 오류 %T", err)
		p = &rooms.Problem{Status: 500, Code: "INTERNAL_ERROR", Detail: "서버에서 오류가 발생했습니다."}
	}
	body := object{"code": p.Code, "detail": p.Detail}
	if len(v.fields) > 0 {
		body["fields"] = v.fields
	}
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(p.Status)
	json.NewEncoder(w).Encode(object{"error": body})
}

func (s *api) handle(w http.ResponseWriter, r *http.Request, op rooms.Operation) error {
	id := r.PathValue("id")
	uid, expires, err := s.authenticate(r)
	cmd := rooms.Command{Op: op, User: rooms.Profile{ID: uid}}
	if err == nil && op != rooms.Submit {
		cmd.User, err = s.User(uid)
	}
	if op == rooms.Socket {
		if err != nil || !time.Now().Before(expires) {
			http.Error(w, "Forbidden", 403)
			return nil
		}
		s.socket(w, r, id, cmd.User, expires)
		return nil
	}
	if err != nil {
		return err
	}
	if err = parseBody(r, &cmd); err != nil {
		return err
	}
	if !time.Now().Before(expires) {
		return rooms.ErrSession
	}
	var data any
	status := http.StatusOK
	if op == rooms.List {
		data, err = s.list(r, uid)
	} else {
		if op == rooms.Create {
			status = http.StatusCreated
		}
		data, err = s.Execute(id, cmd, expires)
	}
	if err != nil {
		return err
	}
	if data == nil {
		// 외부 Date는 Uvicorn이 붙인다. 내부 204는 고정된 응답으로 보낸다.
		w.Header()["Date"] = nil
		w.WriteHeader(http.StatusNoContent)
		return nil
	}
	w.Header().Set("Content-Type", "application/json")
	w.Header().Set("Cache-Control", "no-store")
	w.WriteHeader(status)
	json.NewEncoder(w).Encode(object{"data": data})
	return nil
}
