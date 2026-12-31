# AGENTS.md

## Что это за проект

`python-multi-audio` — Windows-утилита на Python: захватывает системный звук
через WASAPI loopback и отправляет его на несколько выбранных устройств
вывода. Есть GUI на Tkinter и CLI.

Публичный репозиторий не должен содержать локальные пути, секреты и
временные файлы.

## Стек

- Python 3.10+ (проверено на 3.11);
- Windows 10/11;
- `pyaudiowpatch` (PyAudioWPatch) — WASAPI loopback и вывод звука;
- `pytest` — тесты.

Зависимости перечислены в `requirements.txt` и `pyproject.toml`.

## Структура

- `multi_audio/devices.py` — модели устройств, обёртка `PyAudioBackend`,
  поиск/разрешение устройств по индексу или имени;
- `multi_audio/mixer.py` — `BroadcastQueue` (drop-oldest очередь) и
  `BroadcastFanout`;
- `multi_audio/engine.py` — `MultiOutputEngine`: открытие потоков
  PortAudio, callback'и захвата/вывода, запуск и остановка;
- `multi_audio/gui.py` — окно на Tkinter: список выходов с чекбоксами,
  Refresh, Start/Stop, статус и счётчики;
- `multi_audio/cli.py` — argparse CLI: `list`, `run`, `gui`; запуск без
  аргументов у frozen-exe открывает GUI;
- `multi_audio/__main__.py` — запуск через `python -m multi_audio`;
- `run_multi_audio.py` — точка входа для PyInstaller и `python run_multi_audio.py`;
- `multi_audio.spec` — конфигурация PyInstaller (onefile, консольный exe);
- `scripts/build.ps1` — локальная сборка exe и zip;
- `.github/workflows/ci.yml` — тесты и сборка на Windows;
- `.github/workflows/release.yml` — публикация GitHub Release по тегу `v*`;
- `tests/` — юнит-тесты, не требующие реального аудиооборудования.

## Команды разработки

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
python -m pytest
python -m multi_audio --help
python -m multi_audio list
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/build.ps1
```

Запуск приложения: `python -m multi_audio gui` или
`python -m multi_audio run --outputs 10,11`.

## Правила для агентов

- **Не проигрывать звук в тестах.** Все тесты должны использовать фейковые
  потоки/устройства и проходить без реальных аудиоустройств.
- **Только Windows-специфичный бэкенд.** Основная логика (очереди, выбор
  устройств, callback-и) должна оставаться тестируемой через фейки.
- **Не блокировать аудио-callback'и.** В `BroadcastQueue`/`BroadcastFanout`
  нельзя добавлять блокирующие `put()`/`get()` или `sleep()`.
- **Не заявлять синхронизацию, которой нет.** В README/доках писать честно:
  выходы не синхронизированы по часам, коррекции дрейфа нет.
- **Формат MVP:** 16-bit stereo PCM. Если добавляете другой формат или
  ресемплинг — обновляйте `README.md`, `ROADMAP.md` и тесты.
- **Исключения:** `AudioBackendError` — ошибки инициализации/поиска
  устройств, `AudioEngineError` — ошибки открытия/запуска потоков.
  CLI должен печатать понятную ошибку и возвращать ненулевой код.
- **GUI:** Tkinter из стандартной библиотеки. Из аудио-callback'ов нельзя
  трогать виджеты Tk — обновление интерфейса идёт через `root.after()` в
  главном потоке.
- **Пути:** никаких абсолютных локальных путей в коде, тестах и доках.
- **Стиль:** type hints желательны, имена в snake_case, комментарии — по
  делу и на английском (README/ROADMAP/AGENTS — на русском).
- **Лицензия:** новые файлы должны быть совместимы с Beerware (Revision 42),
  указанной в `LICENSE`. Не копировать код из проектов с несовместимыми
  лицензиями.
- **Зависимости:** добавлять только обоснованные зависимости; обновлять и
  `requirements.txt`, и `pyproject.toml`.
- **После изменений:** запускать `python -m pytest` и проверять
  `python -m multi_audio --help` (импорт не должен падать без запуска звука).
- **Релизы:** версия хранится в `multi_audio/__init__.py` и `pyproject.toml`
  (держать синхронно). Публикация — тегом `v*`; workflow сам собирает exe и
  создаёт GitHub Release. Не коммитить `dist/`, `build/` и `*.spec`-мусор
  (сам `multi_audio.spec` коммитить нужно).

## Ограничения MVP

- Только устройство вывода по умолчанию для захвата.
- GUI только на Tkinter, без трея и тёмной темы.
- Нет per-device volume/mute.
- Нет ресемплинга и коррекции дрейфа.
- 1-канальные Hands-Free-устройства скрыты из выбора.
- Не гарантируется работа, если Bluetooth-адаптер не умеет несколько
  одновременных A2DP-выходов.
