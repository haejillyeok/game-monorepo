use crate::error::*;
use rusqlite::{Connection, OpenFlags};
use std::{collections::HashSet, path::Path, sync::Mutex};

#[derive(Debug, PartialEq, Eq)]
pub enum Verdict {
    Accepted,
    Duplicate,
    UnknownNoun,
    WrongStart(Vec<char>),
    DeadEnd,
}

pub fn valid(word: &str) -> bool {
    (2..=32).contains(&word.chars().count()) && word.chars().all(|c| ('가'..='힣').contains(&c))
}

fn last(word: &str) -> char {
    word.chars().next_back().unwrap()
}

fn starts(c: char) -> Vec<char> {
    // 한글 음절은 초성 하나당 중성 21개와 종성 28개 조합으로 이어진다.
    const SYLLABLES_PER_INITIAL: u32 = 21 * 28;
    const NIEUN: u32 = 2;
    const RIEUL: u32 = 5;
    const IEUNG: u32 = 11;

    let offset = c as u32 - '가' as u32;
    let initial = offset / SYLLABLES_PER_INITIAL;
    let remainder = offset % SYLLABLES_PER_INITIAL;
    let vowel = "ㅏㅐㅑㅒㅓㅔㅕㅖㅗㅘㅙㅚㅛㅜㅝㅞㅟㅠㅡㅢㅣ"
        .chars()
        .nth((remainder / 28) as usize)
        .unwrap();
    let next = match initial {
        RIEUL if "ㅏㅐㅗㅚㅜㅡ".contains(vowel) => NIEUN,
        RIEUL if "ㅑㅕㅖㅛㅠㅣ".contains(vowel) => IEUNG,
        NIEUN if "ㅕㅛㅠㅣ".contains(vowel) => IEUNG,
        _ => return vec![c],
    };
    let alternate = '가' as u32 + next * SYLLABLES_PER_INITIAL + remainder;
    vec![c, char::from_u32(alternate).unwrap()]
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

    pub fn judge(&self, word: &str, used: &[String]) -> Result<Verdict> {
        if used.iter().any(|previous| previous == word) {
            return Ok(Verdict::Duplicate);
        }

        let db = self.db.lock().unwrap();
        if !db
            .prepare_cached("SELECT 1 FROM nouns WHERE word=?")?
            .exists([word])?
        {
            return Ok(Verdict::UnknownNoun);
        }

        let allowed = letters(used);
        if !allowed.is_empty() && !allowed.iter().any(|&c| word.starts_with(c)) {
            return Ok(Verdict::WrongStart(allowed));
        }
        if !self.playable(&db, word, used)? {
            return Ok(Verdict::DeadEnd);
        }
        Ok(Verdict::Accepted)
    }

    // 이미 쓴 단어를 빼고도 다음 선택지가 충분한 글자 집합까지 갈 수 있어야 한다.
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
            if !valid(&words[i]) || self.judge(&words[i], &words[..i])? != Verdict::Accepted {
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
        assert_eq!(
            d.judge("역사", &["자력".into()]).unwrap(),
            Verdict::Accepted
        );
        assert_eq!(d.judge("요셉", &[]).unwrap(), Verdict::DeadEnd);
        assert_eq!(d.judge("그룹", &[]).unwrap(), Verdict::Accepted);
        assert!(
            !d.playable(&d.db.lock().unwrap(), "그룹", &["눕혀묻기".into()])
                .unwrap()
        );
    }
}
