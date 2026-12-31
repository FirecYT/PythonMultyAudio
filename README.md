# python-multi-audio

Windows-утилита, которая захватывает системный звук через WASAPI loopback и
одновременно отправляет его на несколько выбранных устройств вывода
(Bluetooth-наушники, колонки, USB-аудиокарты и т.п.).

> Проект находится в стадии MVP. Это не про синхронизацию с точностью до
> микросекунды — задача утилиты в том, чтобы просто удобно «раздать» один
> системный звук на несколько выходов.

## Что умеет

- **GUI на Tkinter** — галочки для выбора нескольких выходов, Refresh, Start/Stop,
  статус и счётчики dropped/underruns; двойной клик по exe открывает GUI;
- `list` — показать WASAPI-устройства вывода и loopback-устройство по умолчанию;
- `run --outputs ...` — захватить системный звук с устройства вывода по
  умолчанию и воспроизвести его на нескольких выбранных выходах;
- `gui` — явно открыть графический интерфейс из командной строки;
- выбор выходов по индексу или подстроке имени (в CLI);
- защита от переполнения очередей: при отставании выхода старые блоки
  отбрасываются, а при нехватке данных пишется тишина;
- тесты на очередь, разрешение устройств, callback-логику, CLI и GUI-хелперы.

## Требования

- Windows 10/11 (x64);
- Python 3.10+ (проверено на 3.11) — только если запускаете из исходников;
- `PyAudioWPatch` (входит в `requirements.txt`);
- хотя бы одно устройство вывода, включённое в Windows.

## Установка из исходников

```powershell
cd python-multi-audio
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Если PowerShell не разрешает активацию venv:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

Для запуска без установки пакета команды выполняются из корня репозитория.
Для установки в venv как консольной команды:

```powershell
python -m pip install -e ".[dev]"
```

## Готовый exe и GitHub Releases

Для обычного запуска на другом компьютере Python не нужен: скачайте
`MultiAudio-v*-win64.zip` (или `.exe`) со страницы
[Releases](../../releases), распакуйте и запустите `MultiAudio.exe`.

Из командной строки (PowerShell или CMD, открытой в папке с exe):

```powershell
.\MultiAudio.exe
.\MultiAudio.exe list
.\MultiAudio.exe run --outputs 10,11
```

Двойной клик по `MultiAudio.exe` (или запуск без аргументов) открывает
графический интерфейс.

### Как пользоваться GUI

1. В списке отметь галочками нужные наушники/колонки.
2. Нажми **Start** — звук с устройства вывода Windows по умолчанию пойдёт на
   все отмеченные выходы.
3. **Stop** останавливает раздачу, **Refresh** перечитывает список устройств
   (например, после подключения новых наушников).
4. Если поменять галочки во время воспроизведения, изменения применятся
   после Stop → Start.

Статус внизу показывает частоту, число выходов и счётчики отставания
(`dropped blocks` / `underruns`).

Сборка portable-версии из исходников (PyInstaller):

```powershell
python -m pip install -r requirements-dev.txt
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/build.ps1
```

> Exe собирается без цифровой подписи, поэтому Windows SmartScreen при
> первом запуске может показать предупреждение «Неизвестный издатель».
> Для личного использования это нормально; для публичного релиза позже
> стоит добавить подпись кода.

Результат появится в `dist/`:

- `MultiAudio.exe` — несжатый exe;
- `MultiAudio-v0.2.1-win64.exe` — exe с версией в имени (вложение релиза);
- `MultiAudio-v0.2.1-win64.zip` — архив с `MultiAudio.exe` для скачивания
  (вложение релиза).

### Как выпустить релиз

1. Обновите версию в `multi_audio/__init__.py` и `pyproject.toml`.
2. Закоммитьте изменения.
3. Поставьте тег и отправьте его на GitHub:

```powershell
git tag v0.2.1
git push origin v0.2.1
```

Реализ также можно запустить вручную без тега: GitHub → Actions →
Release → **Run workflow**, указав версию без `v` (например, `0.2.1`).

Workflow `.github/workflows/release.yml` на Windows соберёт exe, прогонит
тесты и создаст GitHub Release с автоматическими release notes и файлами
`MultiAudio-v*-win64.exe` / `.zip`. Workflow `.github/workflows/ci.yml`
проверяет pull request'ы и обычные пуши в `main`.

## Использование

### CLI (альтернатива GUI)

Перед запуском включи нужные наушники/колонки в Windows. Звук, который
производится в системе на устройстве вывода по умолчанию, будет отправлен
на все выбранные выходы.

#### 1. Посмотреть устройства

```powershell
python -m multi_audio list
python -m multi_audio gui
```

Пример вывода:

```text
WASAPI stereo output devices:
  [  10] Bluetooth Headphones (2 ch, 48000 Hz)
  [  11] USB Speakers (2 ch, 48000 Hz)

Default loopback capture: [  46] Speakers [Loopback] (2 ch, 48000 Hz)
```

Флаг `--all` показывает также моно-выходы (например, Hands-Free-профиль
Bluetooth-гарнитуры). Для музыки их использовать не стоит.

#### 2. Запустить раздачу звука

```powershell
python -m multi_audio run --outputs 10,11
```

Можно выбирать по имени (регистр не важен):

```powershell
python -m multi_audio run --outputs "Bluetooth Headphones,USB Speakers"
```

Остановка — `Ctrl+C`. Для автоматической остановки через N секунд:

```powershell
python -m multi_audio run --outputs 10,11 --duration 30
```

## Как это работает

```text
Системный звук (устройство вывода по умолчанию)
        │
        ▼
WASAPI loopback (PyAudioWPatch)
        │  PCM 16-bit stereo
        ▼
BroadcastFanout
   ├── BroadcastQueue → output callback 0 → устройство 0
   ├── BroadcastQueue → output callback 1 → устройство 1
   └── BroadcastQueue → output callback N → устройство N
```

- Захват идёт через `pyaudiowpatch` (форк PyAudio с WASAPI loopback).
- Формат MVP: 16-bit PCM, stereo, частота берётся у loopback-устройства
  (обычно 48000 Hz).
- Каждый выход имеет собственную очередь и callback; callback никогда не
  блокируется.
- Выходы не синхронизируются по часам. У Bluetooth-устройств разная задержка
  и собственный дрейф часов; для обычного прослушивания это некритично.

## Ограничения MVP

- Только Windows (WASAPI).
- Захватывается только устройство вывода по умолчанию.
- GUI на Tkinter довольно простой: без трея, иконки и тёмной темы.
- Нет регулировки громкости и mute на каждое устройство.
- Нет коррекции дрейфа часов и точной фазовой синхронизации.
- Нет авто-обновления списка устройств при подключении/отключении.
- Выбор 1-канальных Hands-Free-устройств намеренно скрыт.
- Для работы нужно, чтобы Bluetooth-адаптер и Windows умели одновременно
  отдавать звук на несколько A2DP-устройств. Если железо так не умеет,
  программа этого не исправит.

## Тесты

```powershell
python -m pytest
```

Тесты не воспроизводят звук и не требуют реальных аудиоустройств.

## Лицензия

[BEERWARE](LICENSE) (Revision 42). Делай что хочешь, только не забудь
угостить пивом, если встретимся.
