# iWright 0.5.0

iWright는 같은 네트워크에 있는 아이폰을 Wi-Fi로 제어하는 Python 3.11 이상용 라이브러리입니다. iPhone 13 mini(iOS 27.3)에서 Linux ARM64 컨테이너를 통해 Wi-Fi로 설정 화면 읽기, 스크롤, 일반 메뉴 진입과 복귀, 검색 입력란 포커스와 닫기를 확인했습니다. 앱 크기가 누락되거나 화면 응답이 지연되면 호출 제한 시간 안에서 조회만 최대 두 번 더 시도합니다.

공개 진입점은 `sync_idevice`이며 컨텍스트 내부에서 `IDevice`를 제공합니다. iPadOS 실기기 호환성은 아직 검증하지 않았습니다.

## 다른 프로젝트에서 설치

대상 프로젝트의 가상환경에서 배포 파일 경로를 지정합니다.

```sh
python -m pip install ./iwright-0.5.0-py3-none-any.whl
```

소스를 함께 수정할 때는 `python -m pip install -e ../iWright`을 사용하세요. 두 방법 중 하나만 선택합니다. 설치 이름은 `iwright`, import 이름은 `iwright`입니다. 최초 설치 시 의존성을 내려받을 네트워크가 필요합니다.

```python
import os
from iwright import sync_idevice

with sync_idevice(os.environ["IWRIGHT_HOST"], udid=os.environ["IWRIGHT_UDID"],
                 pairing_file=os.environ["IWRIGHT_PAIR_FILE"]) as device:
    print(len(device.read()))
```

IWRIGHT_HOST는 아이폰의 LAN 주소, IWRIGHT_UDID는 기기 식별값, IWRIGHT_PAIR_FILE은 해당 기기의 페어링 plist 경로입니다. 파일은 소스와 분리하고 소유자만 읽을 수 있게 관리하세요. 이 예제는 환경변수를 사용하며 함수 인자에 직접 전달해도 됩니다.

## 화면과 입력 자동화

아래 예시는 한국어 설정 앱의 첫 화면에서 검색창이 비어 있고 한국어 두벌식 키보드 배열을 사용하는 경우입니다. 설정 앱이 이전 화면을 기억할 수 있으므로 검색창이 보이는지 먼저 확인하세요.

```python
import os
from iwright import sync_idevice

with sync_idevice(
    os.environ["IWRIGHT_HOST"],
    udid=os.environ["IWRIGHT_UDID"],
    pairing_file=os.environ["IWRIGHT_PAIR_FILE"],
    auto_wake=True,
    keep_awake=True,
    sleep_on_exit=True,
) as device:
    device.wait_for_unlock(timeout=60)
    device.launch("com.apple.Preferences")
    search = device.get_by_role("search_field")
    search.wait_for()
    search.type("일반", layout="ko", timeout=65)
    assert search.get_value() == "일반"
    search.clear(timeout=65)
```

- `type()`은 빈 일반 입력란에 미국식 키보드의 출력 가능한 ASCII 문자를 한 글자씩 보냅니다. delay 단위는 초입니다. 입력 언어, 자동 수정, 대문자 변환 때문에 실제 결과가 다를 수 있습니다. 긴 입력은 timeout을 늘리세요.
- 기기에서 한국어 두벌식 하드웨어 입력기가 선택된 경우 빈 입력란에 `search.type("일반", layout="ko")`로 한글 음절, 숫자, 공백을 보낼 수 있습니다. 입력 언어는 자동 전환되지 않습니다. iPhone 13 mini의 설정 검색창에서 두벌식으로 `일반`, 영어 키보드로 `42abc`를 입력하고 각각 값을 확인했습니다. `iwright42`는 결과가 일치하지 않은 사례가 있습니다.
- `fill()`은 한글 등 유니코드 문자열로 기존 값을 교체합니다. iOS에서 붙여넣기 허용을 요청할 수 있습니다. `clear()`는 검색창 내부의 한국어 또는 영어 지우기 버튼을 우선 사용합니다. 찾지 못하면 전체 선택 후 삭제를 시도합니다. 설정 검색창에서 Cmd+A가 동작하지 않은 사례가 있어 붙여넣기나 삭제에 실패할 수 있습니다. 세 메서드 모두 포커스와 입력 결과를 확인합니다. 암호 입력란은 지원하지 않습니다.
- 검색창 값이 안내 문구와 같고 내부 지우기 버튼이 감지되지 않으면 빈 값으로 처리합니다. 앱이 버튼을 노출하지 않는 경우 안내 문구와 똑같은 실제 입력을 구별할 수 없습니다.
- `press("Enter")`, `press("Cmd+A")`, `press("Shift+Left")`는 현재 포커스에 직접 전달됩니다. 대상이나 결과를 확인하지 않으므로 먼저 화면을 확인하세요.
- `is_screen_on()`은 백라이트, `is_locked()`는 기기의 PasswordProtected 응답을 조회합니다. `wake()`와 `sleep()`은 화면 전환을 확인하면 True, 이미 원하는 상태면 False를 반환합니다. 화면을 끄면 기기가 잠길 수 있습니다. `wait_for_unlock()`은 사용자의 인증을 기다리며 제한 시간이 지나면 TimeoutError가 발생합니다.
- 세 가지 세션 옵션은 기본값이 모두 False입니다. auto_wake는 연결 후 화면을 깨웁니다. keep_awake는 300초 동안 시스템 유휴 절전을 방지하도록 120초마다 요청합니다. 종료 시 갱신을 멈추며 마지막 요청은 만료까지 남을 수 있습니다. 화면 유지와 자동 잠금 방지는 보장되지 않습니다. sleep_on_exit는 예외 발생 시에도 화면 끄기를 시도합니다. Wi-Fi가 끊기면 연결과 화면 제어가 불가능합니다.
- `list_apps()`, `launch(bundle_id, restart=True)`, `home()`으로 앱을 조회하고 재시작하거나 홈으로 이동합니다. 재시작 시 저장하지 않은 작업이 사라질 수 있습니다.
- `get_by_text("업데", exact=False)`는 대소문자를 무시하고 부분 일치로 찾습니다. `get_by_role("button")`처럼 이름을 생략할 수 있습니다. locator의 `all()`, `count()`, `is_visible()`, `nth(0)`, `wait_for_hidden()`, `scroll_into_view(direction="down")`을 지원합니다. nth는 현재 접근성 순서 기준입니다.
- 기기에서 `double_tap(x, y)`, `long_press(x, y)`, `drag(x1, y1, x2, y2)`, `pinch(scale=2)`를 사용할 수 있습니다. 핀치는 1보다 크면 두 손가락을 벌립니다. 요소에는 `double_click()`과 `long_press()`를 사용합니다.

## 라이브러리 구성

- `iwright/idevice.py`에서 연결 수명과 동기 API를 관리합니다.
- `iwright/locator.py`에서 요소를 찾고 대기, 클릭, 입력을 처리합니다.
- `iwright/connection.py`와 `device.py`가 인증과 기기 서비스를 담당합니다.
- `iwright/accessibility.py`는 화면을 해석하고 `touch.py`, `keyboard.py`는 입력을 전달합니다.
- `iwright/exceptions.py`의 라이브러리 전용 예외는 IDeviceError로 처리할 수 있습니다. TimeoutError와 통신 라이브러리 오류는 별도로 전달됩니다.

## 준비

- iOS 27 이상을 대상으로 합니다. 단일 화면 세로 모드, 아이폰 한 대와 Python 프로세스 한 개를 기준으로 만들었습니다.
- Mac의 Finder에서 USB로 연결해 신뢰를 승인하고 일반 탭의 Wi-Fi 연결 시 이 iPhone 보기 옵션을 적용하세요. Finder의 기기 일련번호를 클릭해 UDID를 확인합니다.
- 아이폰 개발자 모드를 켜고 재시작 후 승인합니다. Mac의 Xcode에서 기기를 개발용으로 준비하거나 [pymobiledevice3의 개발자 서비스 안내](https://github.com/doronz88/pymobiledevice3/blob/63d5494dfb7499304e3195e2712a2ff95af95419/docs/guides/troubleshooting.md#developer-services)를 확인하세요. 이 패키지는 개발자 디스크 이미지를 설치하지 않습니다.
- Mac에서 다른 아이폰 자동화 세션을 종료합니다. USB 케이블을 분리하고 아이폰에서 Wi-Fi IP를 확인하세요. 잠금을 해제하고 민감한 내용이 없는 화면을 열어 둡니다. 공유기에서 단말 간 통신이 허용되어야 합니다.

## Python에서 직접 사용

프로젝트 폴더에서 다음 명령을 실행하세요.

```sh
python3 -m venv .venv
.venv/bin/pip install .
.venv/bin/python -c "from iwright import sync_idevice"
```

```python
from iwright import sync_idevice

with sync_idevice("192.168.0.50", udid="실제-UDID",
                 pairing_file="private/pair.plist") as device:
    for el in device.read():
        print(el.role, el.label, el.frame)
    device.launch("com.apple.Preferences")
    general = device.get_by_text("일반")
    general.scroll_into_view(max_swipes=4)
    general.click()
    device.get_by_text("정보").wait_for(timeout=12)
    device.screenshot("settings.png")
```

- get_by_text는 접근성 이름표가 일치하는 항목을 찾습니다. get_by_role("button", name="일반")으로 역할도 지정할 수 있습니다. 동일한 항목이 여러 개면 ValueError가 발생합니다. click은 자동으로 스크롤하지 않습니다. 세로 목록의 아래쪽을 찾을 때는 scroll_into_view(max_swipes=4)를 먼저 사용하세요. 항목이 보이면 스크롤하지 않습니다.
- wait_for와 get_value의 제한 시간은 초 단위입니다. click은 두 번 연속 같은 요소와 위치를 확인한 다음 한 번 탭합니다. 이동 결과는 다음 화면의 wait_for로 확인하세요.
- get_by_role("search_field", name="검색").fill("서울")은 포커스 확인 후 전체 선택과 붙여넣기를 사용합니다. 기존 클립보드 항목 복구를 시도하지만 권한 안내, 연결 종료, 타임아웃 등으로 복구에 실패할 수 있습니다. 민감한 정보나 비밀번호에는 사용하지 마세요.
- tap(0.5, 0.5)는 화면 중앙을 누릅니다. 좌표는 왼쪽 위를 원점으로 한 0~1 비율입니다. swipe("up")은 손가락을 위로 움직입니다.
- 알림과 시스템 팝업은 화면 트리에 없을 수 있습니다. 동작 도중 화면이 바뀌면 다른 항목이 눌릴 수 있습니다. 오류나 타임아웃이 나면 입력이 전달됐을 수도 있으므로 재시도 전에 화면을 직접 확인하세요.
- 첫 연결 실패 시 IP와 UDID, Wi-Fi 신뢰, 잠금 해제, 개발자 이미지 순으로 점검합니다. 화면 조회만 실패하면 iOS 버전 및 remoteAXService 지원 여부를 확인하세요. 첫 접근성 응답에서 보이는 자식 목록을 따라가며 중심점이 화면 안에 있는 요소를 반환합니다. 추가 응답의 식별자와 전체 부모·자식 구조는 제공하지 않습니다. iOS 버전 및 앱에 따라 역할과 속성이 다를 수 있습니다.

## 의존성과 코드 출처

[pymobiledevice3](https://github.com/doronz88/pymobiledevice3/tree/63d5494dfb7499304e3195e2712a2ff95af95419)의 TCP lockdown, CoreDeviceProxy, UserspaceRsdTunnel, DTX, HID, 앱 실행과 스크린샷을 사용합니다. 내부 DTX API 호환성을 위해 PyPI 버전 11.77.0으로 고정했습니다. 이 의존성의 라이선스는 GPL-3.0-or-later입니다.

접근성 응답은 bpylist2 4.1.1(MIT)을 이용해 해석합니다. iOS 27.3의 설정 앱에서 수집한 속성을 바탕으로 서비스 연결, 아카이브 해석, 역할 판별, 보이는 요소 탐색을 새로 구현했습니다. 기기 화면과 페어링 정보는 배포본에 포함하지 않습니다.

## 라이선스

iWright에는 **GPL-3.0-or-later**가 적용됩니다. [GNU 일반 공중 사용 허가서 제3판](LICENSE) 또는 자유 소프트웨어 재단이 발표한 이후 버전 중 하나를 선택하여 iWright를 재배포하거나 수정할 수 있습니다.

## 0.5.0

IDevice.running_apps() maps visible installed app bundle IDs to live PIDs, including suspended apps. Pass list_apps() results to reuse an inventory. is_running(bundle_id) checks membership. terminate(bundle_id) checks the PID before killing and returns False when absent. restart(bundle_id) launches with kill_existing=True. Both actions can discard unsaved data.

Use battery(), performance(detailed=True), volume_up(), volume_down() and mute() on IDevice. For async clients use async with iwright.keyboard_session(rsd) as press and await press("KeyA", 2) for Shift+A. Keep this context open across consecutive keystrokes for Korean composition. await iwright.discover() returns unverified Bonjour hints on the local IPv4 network. Verify pairing and identity before controlling a device.
