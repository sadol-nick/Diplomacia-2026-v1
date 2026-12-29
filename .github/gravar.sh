#!/usr/bin/env bash
# Grava no repositório o que a rotina mudou: a página (docs/), o cofre criptografado e o calendário.
# Nunca grava as pastas em texto aberto da partida, mesmo que alguém mexa no .gitignore.
set -euo pipefail
git config user.name "Juiz automático"
git config user.email "juiz@users.noreply.github.com"
for p in docs partida/cofre.bin partida/calendario.json; do
  if [ -e "$p" ] || [ -n "$(git ls-files -- "$p")" ]; then git add -A -- "$p"; fi
done
if git diff --cached --name-only | grep -E '^partida/(estado|privado|relatorios|turnos|arquivo)/'; then
  echo "dados sigilosos em texto aberto no commit; nada foi gravado" >&2
  exit 1
fi
mudou_pagina=nao
git diff --cached --quiet -- docs || mudou_pagina=sim
if git diff --cached --quiet; then
  echo "nada a gravar"
else
  git commit -q -m "${1:-Rotina} ($(date -u +%Y-%m-%dT%H:%MZ))"
  for tentativa in 1 2 3; do
    if git pull -q --rebase && git push -q; then echo "gravado"; break; fi
    if [ "$tentativa" = 3 ]; then echo "não consegui gravar no repositório" >&2; exit 1; fi
    sleep $((tentativa * 5))
  done
fi
if [ -n "${GITHUB_OUTPUT:-}" ]; then echo "pagina=$mudou_pagina" >> "$GITHUB_OUTPUT"; fi
