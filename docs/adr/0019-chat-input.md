# 0019 객실 채팅 입력과 비속어 표시

[피그마 모바일 객실 시안](https://www.figma.com/design/vxKDygPS0oXuXGpIxt9Rum/hae-jil-nyeok?node-id=2084-1518)에 따라 [0018](0018-waiting-chat.md)의 임시 입력 제한을 300자로 변경한다. 앞뒤 공백을 제외한 유니코드 코드 포인트를 센다. 빈 메시지는 거절한다.

서버가 [비속어 목록](../../apps/api/domains/rooms/domain/chat.py)에 해당하는 부분만 `***`로 가려서 전송한다. 시안에 구체적인 목록이 없어 기본 목록을 적용했다. 띄어쓰기나 기호를 섞은 변형까지 판별하지는 않는다.

[웹 채팅](../../apps/web/src/features/room-chat/index.tsx)은 전송 버튼이나 Enter로 메시지를 보낸다. 보낸 사람도 서버에서 수신한 내용만 표시한다. 연결별로 최근 100개를 화면에 유지하며 다시 연결할 때 비운다.
