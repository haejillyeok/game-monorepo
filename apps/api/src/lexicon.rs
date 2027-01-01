use crate::error::*;
use rusqlite::{Connection, OpenFlags};
use serde::{Deserialize, Serialize};
use std::{collections::HashSet, path::Path, sync::Mutex};

/// 단어 판정 결과. 점수와 차례는 게임에서 이 결과를 받아 결정한다.
#[derive(Debug, PartialEq, Eq)]
pub enum Verdict {
    Accepted,
    Duplicate,
    UnknownNoun,
    WrongStart(Vec<char>),
    DeadEnd,
}

/// 사전을 조회하기 전에 완성형 한글 2~32자로만 이뤄졌는지 확인한다.
pub fn valid(word: &str) -> bool {
    (2..=32).contains(&word.chars().count()) && word.chars().all(|c| ('가'..='힣').contains(&c))
}

/// 비어 있지 않은 단어에서 다음 차례의 기준이 될 끝 글자를 꺼낸다.
fn last(word: &str) -> char {
    word.chars().next_back().unwrap()
}

/// 끝 글자와 두음법칙으로 바꿀 수 있는 첫 글자를 순서대로 반환한다.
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
    // 중성과 받침은 그대로 두고 초성만 바꾼다. 예를 들어 ‘력’은 ‘역’이 된다.
    let alternate = '가' as u32 + next * SYLLABLES_PER_INITIAL + remainder;
    vec![c, char::from_u32(alternate).unwrap()]
}

/// 다음 단어에 허용할 첫 글자를 구한다. 빈 목록은 첫 글자 제한이 없다는 뜻이다.
pub fn letters(words: &[String]) -> Vec<char> {
    words
        .last()
        .map(|word| starts(last(word)))
        .unwrap_or_default()
}

#[derive(Clone, Copy, Default, Serialize, Deserialize)]
pub enum Dictionary {
    // 사전 버전이 없던 판은 처음부터 끝까지 이전 목록으로 판정한다.
    #[default]
    #[serde(rename = "stdict_2019")]
    Standard2019,
    #[serde(rename = "nikl_202606")]
    Nikl202606,
}

pub struct Lexicon {
    current: Index,
    legacy: Index,
}

impl Lexicon {
    pub fn open(assets: &Path) -> Result<Self> {
        Ok(Self {
            current: Index::open(&assets.join("nouns.sqlite3"))?,
            legacy: Index::open(&assets.join("nouns_2019.sqlite3"))?,
        })
    }

    pub fn index(&self, dictionary: Dictionary) -> &Index {
        match dictionary {
            Dictionary::Standard2019 => &self.legacy,
            Dictionary::Nikl202606 => &self.current,
        }
    }
}

pub struct Index {
    db: Mutex<Connection>,
    safe: HashSet<char>,
    verified: Mutex<HashSet<Vec<String>>>,
}

impl Index {
    /// 명사 사전을 읽기 전용으로 열고, 한 판 내내 이어 갈 단어가 충분한 글자를 미리 읽는다.
    fn open(path: &Path) -> Result<Self> {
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

    /// 중복, 사전 등재 여부, 첫 글자, 한방 단어 순으로 검사한다.
    pub fn judge(&self, word: &str, used: &[String]) -> Result<Verdict> {
        // 첫 글자까지 틀린 중복 단어에도 중복 감점을 적용한다.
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

    /// 미사용 단어를 이어 가며 선택지가 충분한 글자 집합까지 닿을 수 있는지 확인한다.
    fn playable(&self, db: &Connection, word: &str, used: &[String]) -> Result<bool> {
        let mut pending = vec![last(word)];
        let mut seen = HashSet::new();
        while let Some(c) = pending.pop() {
            if self.safe.contains(&c) {
                return Ok(true);
            }
            // 같은 끝 글자로 돌아오면 가능한 다음 단어도 같으므로 순환을 끊는다.
            if !seen.insert(c) {
                continue;
            }
            for first in starts(c) {
                let mut stmt = db.prepare_cached("SELECT word FROM nouns WHERE word GLOB ?")?;
                let mut rows = stmt.query([format!("{first}*")])?;
                while let Some(row) = rows.next()? {
                    let w = row.get_ref(0)?.as_str().map_err(|_| INTERNAL)?;
                    // 판정 중인 단어는 아직 사용 목록에 없으므로 따로 제외한다.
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

    /// 저장된 단어를 제출 순서대로 다시 판정한다. 하나라도 인정할 수 없으면 복원을 거부한다.
    pub fn verify(&self, words: &[String]) -> Result<()> {
        let mut cache = self.verified.lock().unwrap();
        if words.is_empty() || cache.contains(words) {
            return Ok(());
        }
        // 앞에서부터 순서까지 일치하는 가장 긴 검증 기록을 찾고 그 뒤만 검사한다.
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
        Lexicon {
            current: fixture_index("마라탕"),
            legacy: fixture_index("이순신"),
        }
    }

    fn fixture_index(extra: &str) -> Index {
        let db = Connection::open_in_memory().unwrap();
        db.execute_batch("CREATE TABLE nouns(word TEXT PRIMARY KEY);
          INSERT INTO nouns VALUES ('사과'),('과자'),('자력'),('역사'),('그룹'),('눕혀묻기'),('기쁨'),('셉텟'),('요셉');").unwrap();
        db.execute("INSERT INTO nouns VALUES (?)", [extra]).unwrap();
        Index {
            db: Mutex::new(db),
            safe: ['사', '과', '자', '기', '탕', '신'].into_iter().collect(),
            verified: Mutex::default(),
        }
    }

    #[test]
    fn initial_sound_and_blocked_paths() {
        assert_eq!(starts('랑'), vec!['랑', '낭']);
        assert_eq!(starts('녀'), vec!['녀', '여']);
        assert_eq!(starts('여'), vec!['여']);
        let d = fixture().legacy;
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
