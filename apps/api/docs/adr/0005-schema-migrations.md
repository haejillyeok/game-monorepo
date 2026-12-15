# 0005 스키마 변경과 적용 이력 관리

로컬 SQLite와 운영 D1이 같은 스키마를 사용하도록 초기 개발 중에는 모든 테이블 정의를 [0001_initial.sql](../../../../db/migrations/0001_initial.sql) 한 파일에 모은다. 이미 적용한 파일은 수정해도 자동으로 다시 실행되지 않는다. 로컬 실행기는 미적용 파일을 번호순으로 실행하고 이력을 SQLite에 남긴다. `make dev`는 마이그레이션을 먼저 실행하고, Docker Compose도 마이그레이션 성공 후 API를 시작한다. [SQL 원본](../../../../db/migrations/), [로컬 실행기](../../../../infra/db/migrate.py), [Compose 실행 순서](../../../../compose.yaml)

운영에서는 Pulumi가 D1 데이터베이스 리소스를 관리한다. 스키마 변경은 DB 워크플로에서 같은 SQL을 Wrangler로 로컬 D1에 적용해 검증한 뒤, 승인을 받아 운영 D1에 적용한다. [D1 리소스 정의](../../../../infra/pulumi/resources/d1.js), [DB 배포 워크플로](../../../../.github/workflows/db.yml)
