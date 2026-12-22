package wordchain

import (
	"database/sql"
	"errors"
	"fmt"
	"slices"
	"strings"
	"sync"
	"unicode/utf8"

	_ "github.com/mattn/go-sqlite3"
)

type Rules struct {
	db    *sql.DB
	safe  map[rune]bool
	mu    sync.Mutex
	valid map[string]bool
	nouns map[string]bool
}

func Open(path string) (*Rules, error) {
	db, err := sql.Open("sqlite3", "file:"+path+"?mode=ro&immutable=1&_cache_size=-128")
	if err != nil {
		return nil, err
	}
	db.SetMaxOpenConns(1)
	d := &Rules{db: db, safe: map[rune]bool{}, valid: map[string]bool{}}
	rows, err := db.Query("SELECT letter FROM safe")
	if err != nil {
		db.Close()
		return nil, err
	}
	defer rows.Close()
	for rows.Next() {
		var letter string
		if err := rows.Scan(&letter); err != nil {
			return nil, err
		}
		d.safe[last(letter)] = true
	}
	if len(d.safe) == 0 {
		return nil, errors.New("빈 명사 색인")
	}
	return d, rows.Err()
}

func last(word string) rune { r, _ := utf8.DecodeLastRuneInString(word); return r }

func starts(r rune) []string {
	out := []string{string(r)}
	const block = 21 * 28
	i := (r - '가') / block
	v := []rune("ㅏㅐㅑㅒㅓㅔㅕㅖㅗㅘㅙㅚㅛㅜㅝㅞㅟㅠㅡㅢㅣ")[(r-'가')%block/28]
	switch {
	case i == 5 && strings.ContainsRune("ㅏㅐㅗㅚㅜㅡ", v):
		return append(out, string(r+(2-i)*block))
	case i == 5 && strings.ContainsRune("ㅑㅕㅖㅛㅠㅣ", v), i == 2 && strings.ContainsRune("ㅕㅛㅠㅣ", v):
		return append(out, string(r+(11-i)*block))
	}
	return out
}

func (d *Rules) playable(word string, used []string) (bool, error) {
	pending := []rune{last(word)}
	seen := map[rune]bool{last(word): true}
	for len(pending) > 0 {
		r := pending[0]
		pending = pending[1:]
		if d.safe[r] {
			return true, nil
		}
		for _, first := range starts(r) {
			rows, err := d.db.Query("SELECT word FROM nouns WHERE word GLOB ?", first+"*")
			if err != nil {
				return false, err
			}
			for rows.Next() {
				var w string
				if err := rows.Scan(&w); err != nil {
					rows.Close()
					return false, err
				}
				end := last(w)
				if seen[end] || w == word || slices.Contains(used, w) {
					continue
				}
				if d.safe[end] {
					rows.Close()
					return true, nil
				}
				seen[end] = true
				pending = append(pending, end)
			}
			rows.Close()
			if err := rows.Err(); err != nil {
				return false, err
			}
		}
	}
	return false, nil
}

// 읽기 전용 색인에서 확인한 명사만 보관한다. 중복과 한방 단어 판정은 판마다 다르다.
func (d *Rules) contains(word string) (bool, error) {
	d.mu.Lock()
	found := d.nouns[word]
	d.mu.Unlock()
	if found {
		return true, nil
	}

	var n int
	err := d.db.QueryRow("SELECT 1 FROM nouns WHERE word=?", word).Scan(&n)
	if err == sql.ErrNoRows {
		return false, nil
	}
	if err != nil {
		return false, err
	}
	d.mu.Lock()
	if d.nouns == nil || len(d.nouns) >= 2048 {
		d.nouns = make(map[string]bool)
	}
	d.nouns[word] = true
	d.mu.Unlock()
	return true, nil
}

func (d *Rules) judge(word string, used []string, remaining float64) (string, int, error) {
	if slices.Contains(used, word) {
		return "이미 사용한 단어예요", -10, nil
	}
	found, err := d.contains(word)
	if err != nil {
		return "", 0, err
	}
	if !found {
		return "사전에 없는 명사예요", -5, nil
	}
	if len(used) > 0 {
		allowed := starts(last(used[len(used)-1]))
		first, _ := utf8.DecodeRuneInString(word)
		if !slices.Contains(allowed, string(first)) {
			return fmt.Sprintf("‘%s’ 글자로 시작해 주세요", strings.Join(allowed, "’ 또는 ‘")), 0, nil
		}
	}
	ok, err := d.playable(word, used)
	if err != nil || !ok {
		return "한방 단어예요", 0, err
	}
	switch {
	case remaining >= 8:
		return word, 10, nil
	case remaining >= 5:
		return word, 5, nil
	case remaining >= 3:
		return word, 3, nil
	default:
		return word, 1, nil
	}
}

// 사전과 두음법칙이 같아도 앞서 쓴 단어에 따라 한방 단어 판정이 달라진다.
func (d *Rules) verify(words []string) error {
	if len(words) == 0 {
		return nil
	}
	for _, word := range words {
		if strings.ContainsRune(word, '/') {
			return corrupt
		}
	}
	key := strings.Join(words, "/")
	d.mu.Lock()
	ok := d.valid[key]
	d.mu.Unlock()
	if ok {
		return nil
	}
	i := len(words) - 1
	if !ValidWord(words[i]) {
		return corrupt
	}

	if err := d.verify(words[:i]); err != nil {
		return err
	}
	_, points, err := d.judge(words[i], words[:i], 10)
	if err != nil {
		return err
	}
	if points <= 0 {
		return corrupt
	}
	d.mu.Lock()
	if len(d.valid) >= 256 {
		clear(d.valid)
	}
	d.valid[key] = true
	d.mu.Unlock()
	return nil
}

func (d *Rules) Close() error { return d.db.Close() }
