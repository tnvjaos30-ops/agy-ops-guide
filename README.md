# AGY 총괄·실무 분리 & 에이스 AI 운영 가이드 (v2)

누구나 자기 작업 폴더에서 AGY를 **감시·채점 전용 총괄창(BOSS-01) + 에이스 실무창** 구조로 세팅해 바로 돌릴 수 있는 공개 범용 가이드입니다.

- **공개 웹페이지:** https://tnvjaos30-ops.github.io/agy-ops-guide/
- **공용 영상 물리 검문소(`video_gate.py` v2):** https://tnvjaos30-ops.github.io/agy-ops-guide/video_gate.py

## v2 주요 개선 사항
1. **실제 동작하는 `/compact`·복귀 방식 반영**: `/compact`는 사용자가 직접 입력하는 체크리스트로 분리했고, 재부팅 복귀는 `BOSS_01_CHARTER.md`·`TASK_QUEUE.md` 상태 파일을 읽고 이어가도록 수정했습니다.
2. **창 간 소통 수단 명시**: ① 사람 복붙 중계 ② 공유 폴더 `TASK_QUEUE.md` 파일 통신 ③ AGY 서브에이전트 호출 3가지 연결 방식을 안내합니다.
3. **`video_gate.py` v2 업그레이드**: 하단 25% 자막 영역을 제외한 본화면 75%를 2fps·해밍 거리 유사도로 스캔해 자막만 바꾼 클립 재탕까지 차단하며, 쇼츠/강의 비트레이트 기준 분리(`>=250kbps`) 및 Windows·macOS·Linux 공용 폰트 자동 탐색을 지원합니다.

## 빠른 실행
```bash
python video_gate.py "<영상경로.mp4>" --mode longform
python video_gate.py "<쇼츠경로.mp4>" --mode shorts
```
