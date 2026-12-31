# Atualiza os caches do menu e dos icones, se existirem. Nada aqui e obrigatorio:
# sem estas ferramentas o pacote funciona igual. Pode rodar quantas vezes quiser.
if [ -x /usr/bin/update-desktop-database ]; then
  /usr/bin/update-desktop-database -q usr/share/applications >/dev/null 2>&1 || true
fi

if [ -e usr/share/icons/hicolor/icon-theme.cache ]; then
  if [ -x /usr/bin/gtk-update-icon-cache ]; then
    /usr/bin/gtk-update-icon-cache -f -q usr/share/icons/hicolor >/dev/null 2>&1 || true
  fi
fi
