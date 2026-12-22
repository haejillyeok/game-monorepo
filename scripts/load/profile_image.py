"""원본 Go 코드에 계측 분기를 남기지 않고 로컬 프로파일링 이미지를 만든다."""
import shutil
import subprocess
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
API = HERE.parents[1] / "apps/api"


def instrument(path, changes):
    source = path.read_text().replace("import (", 'import (\n\t"haejillyeok/game/internal/timing"')
    for marker, replacement in changes.items():
        if source.count(marker) != 1:
            raise ValueError(f"{path}에서 계측 위치가 바뀌었습니다. {marker}")
        source = source.replace(marker, replacement)
    path.write_text(source)


def build(root):
    shutil.copytree(API, root, dirs_exist_ok=True, ignore=shutil.ignore_patterns(
        ".env*", ".venv", "__pycache__", ".pytest_cache", "nouns.sqlite3", "tests"))
    game = root / "game"
    internal = game / "internal"
    (internal / "timing").mkdir()
    shutil.copy(HERE / "timing.go", internal / "timing")
    instrument(game / "load_profile.go", {
        "io.Copy": "timing.Start()\n io.Copy",
        "pprof.StopCPUProfile()": "timing.Stop()\n pprof.StopCPUProfile()",
    })
    instrument(internal / "rooms/actor.go", {
        "m.mu.Lock()\n\tif m.stopping": 'begin := time.Now()\n m.mu.Lock()\n timing.Since("lock",begin)\n if m.stopping',
        "err := a.ensure()": 'timing.Since("queue",job.received)\n err := a.ensure()',
        "a.current = r": 'defer timing.Since("publish",time.Now())\n a.current = r',
    })
    instrument(internal / "rooms/snapshot.go", {
        '"sync"': '"sync"\n "time"',
        "s.mu.Lock()": 'defer timing.Since("render", time.Now())\n s.mu.Lock()',
    })
    instrument(internal / "transport/stream.go", {
        "size := len(data)": 'defer timing.Since("stream",time.Now())\n size := len(data)',
    })
    instrument(internal / "transport/http.go", {
        'id := r.PathValue("id")': 'if op==rooms.Submit {defer timing.Since("submit",time.Now())}\n id := r.PathValue("id")',
    })
    instrument(internal / "storage/d1.go", {
        "st     Statement": "start time.Time\n st Statement",
        "item := pendingWrite{": "item := pendingWrite{time.Now(),",
        "payload := d.batchPayload": '''timing.Value("batch",int64(len(group)))
        for _,item:=range group {timing.Since("wait",item.start)}
        defer timing.Since("post",time.Now())
        payload := d.batchPayload''',
        "if len(batch) > 1 {": 'defer timing.Since("store",time.Now())\n if len(batch) > 1 {',
    })
    subprocess.run(["docker", "build", "--build-arg", "GAME_BUILD_TAGS=loadprofile",
                    "-t", "game-load-local:timing", root], check=True)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        build(Path(tmp))
