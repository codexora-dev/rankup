# RankUp · 뭉탱이 월드

12월 24일 학교 축제 스포츠 부스를 위한 실시간 랭킹입니다. 서버 노트북 한 대에서 실행하고 관람객, 운영진, 전광판은 같은 로컬 네트워크의 브라우저로 접속합니다. 기본 축제명과 부스명은 관리자 화면에서 변경할 수 있습니다.

[공개 디자인 미리보기](https://codexora-dev.github.io/rankup/)

GitHub Pages에는 보기 전용 예시만 표시됩니다. 현장에서는 서버 노트북과 같은 Wi-Fi의 브라우저에서 운영합니다. 공개 페이지의 **현장 서버 접속**에 전광판 QR의 주소를 입력하면 실제 랭킹이 새 탭에서 열립니다. 서버 창에 표시된 Cloudflare HTTPS 주소로도 접속할 수 있습니다. 관리자 **운영 현황 → 현장 안내**에서는 현장 주소가 채워진 미리보기 링크를 열 수 있습니다.

## 축제 당일 시작

1. 바탕화면의 `RankUp` 폴더에서 `RankUp.exe`를 실행합니다. Python 설치 없이 실행할 수 있습니다.
2. 서버 노트북에서 [관리자 화면](http://127.0.0.1:8000/admin)을 엽니다. 첫 실행 때 계정 이름과 10자 이상의 비밀번호를 설정합니다. 계정 이름은 영문, 숫자, 점, 밑줄, 하이픈으로 3~32자입니다.
3. **종목 → 스포츠 빠른 등록**에서 야구, 농구 또는 제자리멀리뛰기를 고른 뒤 축제 규칙에 맞춰 저장합니다. 그 외 종목은 **종목 추가**에서 등록합니다. 관람객에게 보여 줄 종목은 공개로 설정합니다.
4. **설정 → 운영자 계정 추가**에서 점수 입력을 맡을 사람의 계정을 각각 만듭니다. 운영 기기에서는 서버 창 또는 대시보드에 표시된 LAN 주소 뒤에 `/operator`를 붙여 접속합니다.
5. TV나 프로젝터에서 같은 서버의 `/display`를 열고 **전체 화면**을 누릅니다. 같은 Wi-Fi에 연결된 휴대폰으로 전광판의 QR이 열리는지 확인합니다. 효과음을 사용하려면 관리자 디자인 설정에서 사용을 허용하고 전광판에서도 **효과음 켜기**를 한 번 누릅니다.

| 화면 | 경로 | 용도 |
| --- | --- | --- |
| 관람 | `/`, `/leaderboard` | 공개 종목 한 화면 보기, 종목별 상위 3위와 전체 순위, 전체 종목 참가자 검색 |
| 전광판 | `/display` | 전체 화면, QR, 공개 종목 동시 표시, 순위·신기록 효과 |
| 점수 입력 | `/operator` | 참가자만 등록, 등록과 함께 점수 저장, 본인 기록 수정, 직전 입력 취소 |
| 관리 | `/admin` | 종목·참가자·기록·디자인·백업·계정 및 서버 상태 |

실행 파일과 같은 폴더에 `cloudflared-windows-amd64.exe`가 있으면 RankUp 시작 시 Cloudflare Quick Tunnel이 자동으로 시작됩니다. 외부에서 접속할 때는 서버 창에 표시되는 `https://…trycloudflare.com` 주소를 사용합니다. 이 주소는 서버를 다시 켤 때 바뀌므로 GitHub Pages의 **현장 서버 접속**에는 현재 주소를 입력하세요. [Cloudflare Quick Tunnels 안내](https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/)

현장 Wi-Fi에서만 운영하려면 PowerShell에서 `.\RankUp.exe --no-tunnel`을 사용하세요. 도우미 실행 파일이 없으면 RankUp은 현장 LAN에서 계속 실행됩니다.

서버와 기기는 서로 통신할 수 있는 신뢰 가능한 사설 Wi-Fi에 연결합니다. 학교 게스트 Wi-Fi에서 기기 간 통신이 차단될 수 있으므로 축제 전에 사용할 휴대폰 두 대와 TV로 점수 입력 및 QR을 확인합니다. Windows 방화벽에서 요청하면 축제에 쓰는 사설 네트워크에만 허용합니다. 네트워크 어댑터가 여러 개라 QR에 다른 주소가 표시되면 **설정 → QR에 사용할 서버 주소**에 휴대폰에서 실제로 열리는 `http://서버IP:8000`을 입력합니다. 외부 인터넷에 포트를 공개하지 않습니다. 초기 관리자 설정과 서버 종료 버튼은 서버 노트북의 루프백 주소에서 사용할 수 있습니다.

## 스포츠 종목

| 종목 | 운영자 입력 | 기본 채점 |
| --- | --- | --- |
| 야구 | 안타, 2루타, 3루타, 홈런 버튼을 누르면 점수가 더해집니다. 합계를 직접 입력할 수도 있습니다. | 타격별 1·2·3·4점, 최고 점수 우선 |
| 농구 | 성공 +1, +5 버튼으로 슛 성공 횟수를 셉니다. | 성공 개수 최고 기록 우선 |
| 제자리멀리뛰기 | cm로 직접 입력하거나 m로 입력해 cm로 변환합니다. | 소수점 거리, 가장 긴 기록 우선 |

빠른 등록은 설정값을 채워 줍니다. 저장할 때 점수 범위, 도전 횟수와 공개 여부를 확인하세요. 야구 타격별 배점은 종목 수정에서 바꿀 수 있습니다. 기존 종목의 이름과 점수를 유지하면서 **입력 방식**만 바꿀 수도 있습니다.

## 채점과 운영

- 높은 점수 우선은 농구 성공 횟수 등, 낮은 점수 우선은 시간 측정 등에 사용합니다. 점수는 최대 4자리 소수부를 입력할 수 있습니다. 평균은 원래 정밀도로 순위를 정하고 화면에 소수 4자리까지 표시합니다.
- 공동 순위에서는 동점 뒤의 순위를 건너뜁니다. 예를 들어 1위가 2명이면 다음은 3위입니다. 먼저 기록한 참가자 우선을 선택하면 최고 기록은 해당 최고 기록을 처음 남긴 시각, 최신·누적·평균은 해당 유효 기록들의 마지막 도전 시각으로 동점을 구분합니다.
- 종합 랭킹을 쓰려면 각 종목에 1위부터 받을 배점을 입력하고 **설정 → 종합 랭킹 표시**를 켭니다. 공개된 종목에서 공동 순위 참가자는 같은 순위의 배점을 받습니다. 예를 들어 공동 1위 두 명과 3위 한 명에게 각각 1위, 1위, 3위 배점을 줍니다.
- 닉네임과 선택한 참가 번호만 등록합니다. 같은 닉네임이나 참가 번호가 있으면 기존 참가자를 선택합니다. 관람객에게 닉네임과 참가 번호가 표시됩니다.
- 운영자는 본인이 입력한 진행 중 종목의 기록을 수정할 수 있습니다. 아직 수정하지 않은 본인의 가장 최근 입력은 **직전 입력 취소**로 되돌릴 수 있습니다. 관리자는 삭제한 참가자를 복구할 수 있습니다. 종목 상태를 일시 중지 또는 종료로 바꾸면 새 기록 입력이 차단되며 공개 설정은 별도로 유지됩니다.
- Wi-Fi가 잠시 끊어지면 화면에 재연결 상태가 표시됩니다. 새 점수 입력은 연결 상태를 확인한 뒤 재시도합니다. 입력값을 바꾸지 않고 같은 저장 요청을 다시 보내면 서버가 중복 기록을 만들지 않습니다.
- 끝나면 서버 노트북에서 **운영 현황 → 서버 종료**를 누르거나 서버 콘솔에서 **Ctrl+C**를 사용합니다. 종료 백업 로그를 확인한 뒤 노트북을 닫습니다.

## 저장, 백업, 복원

- 실행 파일 옆 `RankUpData` 폴더가 자동으로 만들어집니다. `state.json`은 버전 1 스키마이며 행사 설정, 종목, 참가자, 점수, 계정, 변경 이력과 업로드 이미지를 하나의 UTF-8 JSON 스냅샷에 저장합니다. 파일 잠금 안에서 스냅샷을 갱신하고 임시 파일 동기화 후 교체합니다. `rankup.log`에 저장 및 백업 오류가 기록됩니다.
- 서버 시작과 정상 종료, 기본 5분 간격, 주요 변경 전, 관리자 수동 요청 때 ZIP 백업을 생성합니다. `RankUpData/backups`에 저장하고 생성한 ZIP을 다시 열어 데이터 스키마와 압축 검사를 통과하는지 확인합니다. 기본 로컬 보관 한도는 14일과 200개입니다. 최근 백업과 경고는 관리자 화면에서 확인할 수 있습니다.
- USB에 복사하려면 USB에 폴더를 만든 뒤 **설정 → 외부 백업 폴더**에 서버 노트북의 절대 경로를 입력합니다. 예를 들어 `E:\RankUp-Backups`입니다. 외부 저장 장치의 ZIP은 운영자가 직접 정리합니다. 계정 정보와 운영 기록이 포함된 백업 및 데이터 폴더는 운영진만 접근할 수 있는 장소에 보관합니다.
- 정상 운영 중 복원은 **관리자 → 백업 → 복원**에서 실행합니다. 현재 데이터가 먼저 ZIP으로 보관되고, 유효한 백업을 읽어 저장한 뒤 모든 계정 세션이 종료됩니다. 복원 시점의 비밀번호로 다시 로그인합니다.
- 손상된 파일로 관리자 화면에 접근할 수 없으면 서버를 먼저 정상 종료한 뒤 PowerShell에서 다음을 실행합니다. 현재 파일은 `preserved-….json`으로 보존됩니다. 오류가 나면 `RankUpData/rankup.log`와 복구할 ZIP의 경로를 확인합니다.

```powershell
Set-Location -LiteralPath "$([Environment]::GetFolderPath('Desktop'))\RankUp"
.\RankUp.exe --recover 'E:\RankUp-Backups\rankup-백업파일이름.zip'
```

데이터 폴더가 다른 곳에 있을 때는 `--data-dir 'D:\Festival\RankUpData'`를 실행과 복구 명령 모두에 붙입니다. 같은 폴더를 두 서버가 동시에 사용할 수 없습니다.

## 소스 실행, 테스트, EXE 재빌드

개발 환경은 Windows와 Python 3.14입니다. 최초 의존성 설치와 빌드에는 패키지 다운로드가 필요합니다. 최근 빌드의 Windows 실행 파일에는 템플릿, Pretendard, 아이콘, 마스코트, QR 생성에 필요한 리소스가 포함됩니다.

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe run.py
```

```powershell
.\.venv\Scripts\python.exe -m pytest -q
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\build.ps1
$env:RANKUP_TEST_EXE = (Resolve-Path .\RankUp.exe).Path
.\.venv\Scripts\python.exe -m pytest tests/test_browser.py -q
Remove-Item Env:\RANKUP_TEST_EXE
```

브라우저 테스트는 설치된 Chrome 또는 Edge를 사용합니다. 둘 다 없으면 Playwright에 Chromium을 설치합니다. 테스트는 임시 데이터 경로에서 실행합니다. 재빌드할 때는 실행 중인 RankUp을 종료합니다. `RankUp.exe`를 교체해도 같은 위치의 `RankUpData`에 저장한 기록이 유지됩니다. 배포할 때는 Windows x64 노트북의 쓰기 가능한 폴더에 EXE를 넣습니다. 기존 데이터도 옮길 경우 서버를 종료하고 `RankUpData`를 함께 복사합니다.

## GitHub Pages 갱신

` .\.venv\Scripts\python.exe scripts/export_pages.py `를 실행하면 공유 템플릿과 공개 화면 리소스로 `docs/`를 다시 만듭니다. GitHub Pages의 게시 원본은 `main` 브랜치의 `/docs`입니다. `RankUpData`에는 실제 계정과 기록이 들어 있으므로 로컬에 보관합니다.

## 화면 리소스

Pretendard Variable v1.3.9는 로컬 배포본이며 SIL Open Font License 전문은 `rankup/static/OFL-Pretendard.txt`에 들어 있습니다. 아이콘은 일관된 선 굵기의 자체 벡터 도형입니다. 기본 부스 마스코트는 내장 이미지 생성 도구로 제작한 `rankup/static/booth-hero.webp`입니다. 생성 지시문은 아래와 같습니다.

> Wide landscape website hero illustration for a Korean school festival game booth, ratio 3:2 or wider. Original toy-like cobalt blue three-lobed blob mascot, simple expressive eyes, victorious hands raised in the air, on a small glowing arcade podium, subtle five-point stars and three violet confetti pieces, premium stylized 3D vinyl designer toy scene. Composition with mascot centered at 75% horizontally, use left half as uninterrupted dark navy negative space for separate web titles. Simple navy background and crisp cobalt/indigo rim light, high saturation confined to right. Playful school arcade contemporary esports visual, readable silhouette. No text, numbers, logos, letters or watermark.

