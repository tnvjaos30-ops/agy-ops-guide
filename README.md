# AGY 총괄·실무 분리 & 에이스 AI 운영 가이드

누구나 자기 작업 폴더에서 AGY를 **감시·채점 전용 총괄창(BOSS-01) + 에이스 실무창** 구조로 세팅해 바로 돌릴 수 있는 공개 가이드입니다.

- **공개 웹페이지:** https://tnvjaos30-ops.github.io/agy-ops-guide/
- **공용 영상 물리 검문소(`video_gate.py`):** https://tnvjaos30-ops.github.io/agy-ops-guide/video_gate.py

## 빠른 사용법
1. 웹페이지에서 **1단계 ~ 6단계 프롬프트**를 순서대로 복사해 AGY 창에 붙여 넣습니다.
2. `video_gate.py`를 작업 폴더에 저장한 뒤 아래 명령으로 완성 영상을 검사합니다(`FFmpeg` 필요).
   ```bash
   python video_gate.py "<영상경로.mp4>" --mode longform
   ```
3. `Exit 0` 통과본 + 자동 생성된 16분할(`4x4`) 연락시트만 총괄창에 제출해 90점 이상일 때만 업로드합니다.
