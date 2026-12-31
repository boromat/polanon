#!/bin/bash
# Cała poprzeczka jakości naraz: haki pre-commit (mogą poprawić pliki), ruff, format, mypy i pełny pytest z pokryciem, w równoległych torach.
# Użycie z katalogu repozytorium: docs/audyt/poprzeczka.sh [VENV] [KATALOG_WYNIKÓW]
# Najwyżej trzy tory ładują model spaCy (ok. 0,7 GB każdy): na maszynie z 2,5 GB wolnej pamięci
# więcej by się nie zmieściło. Plik testów, którego nie ma na listach, trafia do toru 4.
# Przy małej pamięci: PO_KOLEI=1 uruchamia tory jeden po drugim, więc naraz jest najwyżej jeden model.
set -u
V=${1:-.venv312}; O=${2:-/tmp/polanon-poprzeczka}
mkdir -p "$O" && rm -f "$O"/cov.* "$O"/tor*.txt "$O"/kody.txt
export HAYSTACK_TELEMETRY_ENABLED=False PYTHONDONTWRITEBYTECODE=1
pliki() { for n in "$@"; do echo "tests/test_$n.py"; done; }
mapfile -t T1 < <(pliki ner_guard ml_filter arbiter fastpdn span_features)
mapfile -t T2 < <(pliki quotes names_guard allowlist turn institutions public_api external_benchmark)
mapfile -t T3 < <(ls tests/test_gateway*.py tests/test_docs*.py
                  pliki cli keyfile haystack examples layering readme_rag)
mapfile -t T4 < <(ls tests/test_*.py | grep -vxFf <(printf '%s\n' "${T1[@]}" "${T2[@]}" "${T3[@]}"; pliki agent_benchmark benchmark))
testy() {
  local nr=$1; shift
  COVERAGE_FILE=$O/cov.$nr "$V/bin/python" -m pytest "$@" -p no:cacheprovider -ra --durations=3 \
    --cov=polanon --cov-report= --cov-fail-under=0 > "$O/tor$nr.txt" 2>&1
  echo "pytest tor $nr: kod $?" >> "$O/kody.txt"
}
sprawdz() { "$V/bin/$1" "${@:2}" > "$O/tor-$1-$2.txt" 2>&1; echo "$1 $2: kod $?" >> "$O/kody.txt"; }
# Haki idą przed testami, bo zmieniają pliki. Rozpakowany sdist nie jest repozytorium, więc ich nie ma.
if [ -e .git ]; then sprawdz pre-commit run --all-files; fi
# Benchmark agenta trwa najdłużej, więc jego dwie rozłączne połowy idą za dwoma krótszymi torami.
w_tle() { if [ -n "${PO_KOLEI:-}" ]; then "$@"; else "$@" & fi; }
grupa1() { testy 1 "${T1[@]}"; testy 5 $(pliki agent_benchmark benchmark) -k "not paranoid"; }
grupa3() { testy 3 "${T3[@]}"; testy 6 $(pliki agent_benchmark benchmark) -k paranoid; }
grupa4() { testy 4 "${T4[@]}"; sprawdz ruff check .; sprawdz ruff format --check .; sprawdz mypy polanon; }
w_tle grupa1; w_tle testy 2 "${T2[@]}"; w_tle grupa3; w_tle grupa4
wait
export COVERAGE_FILE=$O/cov.razem
"$V/bin/python" -m coverage combine --keep "$O"/cov.[1-6] > /dev/null
"$V/bin/python" -m coverage report > "$O/pokrycie.txt"; echo "pokrycie >= 90%: kod $?" >> "$O/kody.txt"
[ -e "$O/tor-pre-commit-run.txt" ] && grep -v INFO "$O/tor-pre-commit-run.txt"
grep -hE '^(SKIPPED|FAILED|ERROR)| (passed|failed)|error' "$O"/tor[1-6].txt
sort "$O/kody.txt"; tail -1 "$O/pokrycie.txt"
! grep -qv 'kod 0$' "$O/kody.txt"
