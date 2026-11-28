# Лабораторная работа: FUSE и гибридное хранилище (WSL2)

Проект соответствует трём заданиям FUSE_Lab_Guide.docx. Python + SQLite + FUSE, сравнительный benchmark S3, гибридное хранилище в Docker. Все команды ниже выполнять в **Ubuntu внутри WSL2**, если не сказано иное. Рабочая копия лучше в `~/...`, не `/mnt/c/...`.

## 0. Подготовка и перенос в форк
В PowerShell: `wsl -l -v` (версия Ubuntu должна быть 2). При необходимости `wsl --update` и `wsl --shutdown`, затем открыть Ubuntu. В Ubuntu:

```bash
ls -l /dev/fuse
sudo apt update
sudo apt install -y python3 python3-venv python3-pip fuse libfuse2 s3fs sqlite3 curl wget unzip git
```
На Ubuntu 24.04 пакет libfuse2 может называться libfuse2t64; если apt предлагает удалить важные компоненты окружения, не подтверждайте автоматически. Для fusepy требуется libfuse версии 2, а не только libfuse3. Если `/dev/fuse` отсутствует, сначала исправьте WSL2/ядро; обычная директория не заменяет устройство.

Docker: установите Docker Desktop на Windows, включите WSL 2 engine и Settings → Resources → WSL Integration для Ubuntu. Или используйте уже установленный Docker Engine внутри WSL. Проверьте:
```bash
docker version
docker compose version
```
Не запускайте два Docker-демона одновременно без необходимости.

Скачайте архив, например в Windows Downloads. В WSL перейдите в уже клонированный форк (`cd ~/имя-репозитория`, подставьте своё имя). Проверьте `git remote -v` и `git status`. Затем:
```bash
unzip /mnt/c/Users/ИМЯ_ПОЛЬЗОВАТЕЛЯ/Downloads/fuse_lab.zip -d .
cd fuse_lab
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```
Если папка лабораторной уже существует, скопируйте файлы в нужное место без перезаписи других работ. Везде ниже команды предполагают текущую папку `fuse_lab` (если после задания сменили каталог, вернитесь в неё). Во втором терминале тоже активируйте `.venv`, либо используйте прямой путь к Python.

## 1. SQLite FUSE
```bash
cd task1
python -m coverage run --source=database,sqlitefs -m unittest -v
python -m coverage report -m
sudo mkdir -p /mnt/sqlitefs
sudo chown "$(id -u):$(id -g)" /mnt/sqlitefs
python sqlitefs.py /mnt/sqlitefs --database test.db --foreground
```
Последняя команда занимает первый терминал (это нормально). Во втором терминале Ubuntu из `fuse_lab/task1`:
```bash
bash test_mount.sh
printf 'Persistent data\n' > /mnt/sqlitefs/persist.txt
ls -la /mnt/sqlitefs
fusermount -u /mnt/sqlitefs
sqlite3 test.db 'SELECT path,size,mode FROM files;'
```
В первом терминале повторите команду монтирования. Во втором:
```bash
cat /mnt/sqlitefs/persist.txt
fusermount -u /mnt/sqlitefs
```
Сделайте скриншоты тестов, покрытия, `ls`, SQL и чтения после повторного монтирования. DB находится вне точки монтирования. `files` содержит метаданные; `file_data` хранит BLOB по 4096 байт. Транзакции и RLock защищают параллельные callbacks. Разреженные участки читаются нулями. POSIX-права проверяет ядро (`default_permissions`). Учебная реализация не поддерживает hard links, symlinks и сохранение открытого дескриптора после unlink/rename.

## 2. Benchmark S3
Из `fuse_lab`:
```bash
cd task2
# goofys: бинарник из методички, для x86_64
wget -O /tmp/goofys https://github.com/kahing/goofys/releases/download/v0.24.0/goofys
sudo install -m 755 /tmp/goofys /usr/local/bin/goofys

docker compose up -d
bash mount.sh
export AWS_ACCESS_KEY_ID=minioadmin AWS_SECRET_ACCESS_KEY=minioadmin123 AWS_DEFAULT_REGION=us-east-1
export AWS_EC2_METADATA_DISABLED=true
# короткая проверка всех 3 способов
python -m benchmark.main --count 3 --small-count 5 --out results_smoke
# основной эксперимент
python -m benchmark.main --out results
```
Если `wget` не работает, проверьте ссылку/доступ GitHub; не используйте произвольный бинарник из непроверенных источников. Для ARM нужен подходящий бинарник или сборка. Если `mount.sh` сообщает `Already mounted`, сначала выполните `bash unmount.sh`, только если это ваши учебные точки монтирования. Если Docker Desktop не доступен из WSL, проверьте интеграцию. MinIO Console: http://localhost:9001, локальные учебные credentials `minioadmin / minioadmin123`.

Нагрузки: sequential_write/read (100 × 1 MiB), random_read (100 случайных блоков по 4 KiB из 1 MiB), small_files (1000 × 4 KiB), metadata_stat/delete (100). Random I/O выбран как случайное чтение, а не перезапись: goofys не поддерживает произвольную запись по смещению, а S3 API использует целые объекты. Это сопоставимая нагрузка на всех трёх интерфейсах. Данные и offsets одинаковы (seed=42); ключи уникальны; временные объекты удаляются.

`results/` содержит `results.csv`, `results.json` (включая сырые задержки и ошибки), графики PNG. Скорость в десятичных MB/s; размер блока задан в двоичных KiB/MiB. IOPS = успешные операции / общее время; latency только для успешных операций, ошибки отдельно. Время подготовки и очистки не включено; запись включает открытие/закрытие файла или PUT, чтение включает проверку полученных данных. Это клиентский end-to-end тест с обычными кэшами; не гарантируется cold-cache и одинаковая долговечность записи. Для сравнения повторите несколько раз, например `--out results_run2` и `--out results_run3`, и укажите медиану. Сохраните сведения о CPU/RAM, WSL, Docker, версиях клиентов (`uname -a`, `lscpu`, `free -h`, `docker version`, `s3fs --version`, `goofys --version`).

Перестроить графики без новых замеров:
```bash
python -m benchmark.main --plot-json results/results.json --out results
```
По окончании **до запуска задания 3**:
```bash
bash unmount.sh
docker compose down
cd ..
```
Не добавляйте `-v`, если данные нужны. Оба задания используют порты 9000/9001, запускайте их последовательно.

## 3. Гибридное хранилище
```bash
cd task3_hybrid_storage
python -m unittest -v
docker compose up -d --build
docker compose ps
docker compose logs --tail=50 s3fs
```
Дождитесь статуса `healthy` у s3fs (проверка mountpoint). Если FUSE не работает из-за ограничений Docker, проверьте `/dev/fuse` именно в Docker engine; в учебной конфигурации в крайнем случае можно добавить `privileged: true` сервису `s3fs`, как в методичке (даёт контейнеру расширенные права, только для локального стенда). Если Docker сообщает об отсутствии AppArmor, удалите строку `security_opt: [apparmor:unconfined]` и повторите запуск.

```bash
docker compose exec s3fs python3 -m app.main
```
Внутри CLI:
```
put test.txt Hello, Hybrid Storage!
get test.txt
status
migrate
exit
```
Обычные пороги 7 и 30 дней, поэтому `migrate` сразу после put не переместит файл. Для демонстрации всех уровней:
```bash
docker compose exec s3fs python3 -m app.main --demo
```
Ожидается HOT → WARM → COLD → HOT, содержимое сохраняется. Во время демонстрации пороги 1/2 секунды; обычный каталог метаданных не затрагивается. Фоновый мигратор работает в обычном режиме раз в 60 секунд. Проверить сохранность после перезапуска: `docker compose restart s3fs`, дождаться healthy, затем `docker compose exec s3fs python3 -m app.main --command 'get test.txt'`.

`ARCHITECTURE.md` содержит схему, бизнес-требования, TCO и план внедрения. COLD — симуляция отдельным volume. CLI и s3fs находятся в одном контейнере, чтобы избежать проблем mount propagation между контейнерами в WSL. Скриншоты: compose ps, обычный CLI, ускоренная миграция, MinIO console (объекты WARM могут исчезнуть после перехода на COLD/HOT).

```bash
docker compose down
```
Не добавляйте `-v` без намерения удалить данные всех уровней.

## 4. Отправка на GitHub
Из папки `fuse_lab` вернитесь в корень форка:
```bash
cd "$(git rev-parse --show-toplevel)"
git status
git add fuse_lab
git diff --cached --stat
git commit -m "Complete FUSE and hybrid storage lab"
git push
```
Если ветка ещё не отслеживает origin: `git push -u origin HEAD`. Если папка называется иначе, замените `fuse_lab` в git add. Результаты бенчмарка игнорируются по умолчанию; для сдачи приложите CSV/JSON/PNG в отчёт либо явно добавьте выбранные результаты через `git add -f`. Не коммитьте виртуальную среду, базы и личные credentials.

## Проверки, выполненные при подготовке
- SQLite: 6 unit-тестов, 99% покрытия строк (207 statements, 2 missed; main исключён как требующий FUSE).
- Benchmark: локальный smoke-test 6 нагрузок, 0 ошибок, CSV/JSON и 16 PNG. Это не S3-замеры.
- Hybrid: 3 unit-теста и ускоренная демонстрация на локальных папках, миграция и promotion успешны.
- Реальные mount FUSE, Docker/MinIO и goofys не запускались: в среде подготовки отсутствуют `/dev/fuse` и Docker. Их необходимо проверить в WSL.
