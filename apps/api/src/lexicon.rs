use crate::error::*;
use rusqlite::{Connection, OpenFlags};
use std::{collections::HashSet, path::Path, sync::Mutex};

pub fn valid(word: &str) -> bool {
    (2..=32).contains(&word.chars().count()) && word.chars().all(|c| ('가'..='힣').contains(&c))
}

fn last(word: &str) -> char {
    word.chars().next_back().unwrap()
}

pub fn starts(c: char) -> Vec<char> {
    let offset = c as u32 - '가' as u32;
    let first = offset / 588;
    let vowel = "ㅏㅐㅑㅒㅓㅔㅕㅖㅗㅘㅙㅚㅛㅜㅝㅞㅟㅠㅡㅢㅣ"
        .chars()
        .nth((offset % 588 / 28) as usize)
        .unwrap();
    let next = match first {
        5 if "ㅏㅐㅗㅚㅜㅡ".contains(vowel) => 2,
        5 if "ㅑㅕㅖㅛㅠㅣ".contains(vowel) => 11,
        2 if "ㅕㅛㅠㅣ".contains(vowel) => 11,
        _ => return vec![c],
    };
    vec![
        c,
        char::from_u32('가' as u32 + next * 588 + offset % 588).unwrap(),
    ]
}

pub fn letters(words: &[String]) -> Vec<char> {
    words
        .last()
        .map(|word| starts(last(word)))
        .unwrap_or_default()
}

pub struct Lexicon {
    db: Mutex<Connection>,
    safe: HashSet<char>,
    verified: Mutex<HashSet<Vec<String>>>,
}

impl Lexicon {
    pub fn open(path: &Path) -> Result<Self> {
        let db = Connection::open_with_flags(path, OpenFlags::SQLITE_OPEN_READ_ONLY)?;
        let safe = db
            .prepare("SELECT letter FROM safe")?
            .query_map([], |row| row.get::<_, String>(0))?
            .map(|row| row.map(|s| last(&s)))
            .collect::<rusqlite::Result<HashSet<_>>>()?;
        if safe.is_empty() {
            return Err(INTERNAL);
        }
        Ok(Self {
            db: Mutex::new(db),
            safe,
            verified: Mutex::default(),
        })
    }

    fn playable(&self, db: &Connection, word: &str, used: &[String]) -> Result<bool> {
        let mut pending = vec![last(word)];
        let mut seen = HashSet::new();
        while let Some(c) = pending.pop() {
            if self.safe.contains(&c) {
                return Ok(true);
            }
            if !seen.insert(c) {
                continue;
            }
            for first in starts(c) {
                let mut stmt = db.prepare_cached("SELECT word FROM nouns WHERE word GLOB ?")?;
                let mut rows = stmt.query([format!("{first}*")])?;
                while let Some(row) = rows.next()? {
                    let w = row.get_ref(0)?.as_str().map_err(|_| INTERNAL)?;
                    if w == word || used.iter().any(|u| u == w) {
                        continue;
                    }
                    let end = last(w);
                    if self.safe.contains(&end) {
                        return Ok(true);
                    }
                    if !seen.contains(&end) {
                        pending.push(end)
                    }
                }
            }
        }
        Ok(false)
    }

    pub fn judge(&self, word: &str, used: &[String], left: f64) -> Result<(String, i64)> {
        if used.iter().any(|u| u == word) {
            return Ok(("이미 사용한 단어예요".into(), -10));
        }
        let db = self.db.lock().unwrap();
        if !db
            .prepare_cached("SELECT 1 FROM nouns WHERE word=?")?
            .exists([word])?
        {
            return Ok(("사전에 없는 명사예요".into(), -5));
        }
        let allowed = letters(used);
        if !allowed.is_empty() && !allowed.iter().any(|&c| word.starts_with(c)) {
            let prefix = allowed
                .iter()
                .map(char::to_string)
                .collect::<Vec<_>>()
                .join("’ 또는 ‘");
            return Ok((format!("‘{prefix}’ 글자로 시작해 주세요"), 0));
        }
        if !self.playable(&db, word, used)? {
            return Ok(("한방 단어예요".into(), 0));
        }
        let points = if left >= 8.0 {
            10
        } else if left >= 5.0 {
            5
        } else if left >= 3.0 {
            3
        } else {
            1
        };
        Ok((word.into(), points))
    }

    pub fn verify(&self, words: &[String]) -> Result<()> {
        let mut cache = self.verified.lock().unwrap();
        if words.is_empty() || cache.contains(words) {
            return Ok(());
        }
        let prefix = (1..words.len())
            .rev()
            .find(|&i| cache.contains(&words[..i]))
            .unwrap_or(0);
        for i in prefix..words.len() {
            if !valid(&words[i]) || self.judge(&words[i], &words[..i], 10.0)?.1 <= 0 {
                return Err(CORRUPT);
            }
        }
        if cache.len() >= 256 {
            cache.clear()
        }
        cache.insert(words.to_vec());
        Ok(())
    }
}

#[cfg(test)]
pub mod tests {
    use super::*;
    pub fn fixture() -> Lexicon {
        let db = Connection::open_in_memory().unwrap();
        db.execute_batch("CREATE TABLE nouns(word TEXT PRIMARY KEY);
          INSERT INTO nouns VALUES ('사과'),('과자'),('자력'),('역사'),('그룹'),('눕혀묻기'),('요셉'),('셉텟');").unwrap();
        Lexicon {
            db: Mutex::new(db),
            safe: ['사', '과', '자', '기'].into_iter().collect(),
            verified: Mutex::default(),
        }
    }

    #[test]
    fn initial_sound_and_blocked_paths() {
        assert_eq!(starts('랑'), vec!['랑', '낭']);
        assert_eq!(starts('녀'), vec!['녀', '여']);
        assert_eq!(starts('여'), vec!['여']);
        let d = fixture();
        assert_eq!(d.judge("역사", &["자력".into()], 8.0).unwrap().1, 10);
        assert_eq!(d.judge("요셉", &[], 9.0).unwrap().1, 0);
        assert_eq!(d.judge("그룹", &[], 9.0).unwrap().1, 10);
        assert!(
            !d.playable(&d.db.lock().unwrap(), "그룹", &["눕혀묻기".into()])
                .unwrap()
        );
    }
}
