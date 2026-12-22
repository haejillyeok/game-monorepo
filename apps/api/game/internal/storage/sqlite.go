package storage

import "database/sql"

type SQLite struct{ *sql.DB }

func (s SQLite) Read(q string, args ...any) ([][]any, error) {
	rows, err := s.Query(q, args...)
	if err != nil {
		return nil, err
	}
	defer rows.Close()
	cols, err := rows.Columns()
	if err != nil {
		return nil, err
	}
	var out [][]any
	for rows.Next() {
		row := make([]any, len(cols))
		ptrs := make([]any, len(cols))
		for i := range row {
			ptrs[i] = &row[i]
		}
		if err := rows.Scan(ptrs...); err != nil {
			return nil, err
		}
		out = append(out, row)
	}
	return out, rows.Err()
}

func (s SQLite) Write(batch []Statement) (bool, error) {
	tx, err := s.Begin()
	if err != nil {
		return false, err
	}
	defer tx.Rollback()
	var written int
	err = tx.QueryRow(batch[0].SQL, batch[0].Params...).Scan(&written)
	if err == sql.ErrNoRows {
		return false, nil
	}
	if err != nil {
		return false, err
	}
	for _, st := range batch[1:] {
		if _, err = tx.Exec(st.SQL, st.Params...); err != nil {
			return false, err
		}
	}
	return true, tx.Commit()
}
