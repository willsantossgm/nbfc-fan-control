# NBFC Fan Control

Aplicativo GUI em GTK3 para Ubuntu para controlar as ventoinhas do notebook usando o **NBFC** (`nbfc`).

## Funcionalidades

- Monitoramento em tempo real (a cada 2s) de temperatura, modo (`AUTO` / `MANUAL`) e velocidade das ventoinhas via `nbfc status`.
- **Ativar Ventoinhas (100%)**: define todas as ventoinhas detectadas para `100%` (`nbfc set -f <id> -s 100`) usando `pkexec`.
- **Modo Automático**: retorna o controle para automático (`nbfc set -a`) usando `pkexec`.
- **Velocidade personalizada**: slider de `0%` a `100%` para ajuste manual.

## Requisitos

- Ubuntu / Linux com Python 3 e PyGObject (`python3-gi`, GTK 3)
- `nbfc` instalado e configurado
- `pkexec` (PolicyKit) para autenticação gráfica

## Como executar

```bash
python3 fan_control.py
```

## Instalar atalho no menu do Ubuntu

```bash
mkdir -p ~/.local/share/icons/hicolor/scalable/apps ~/.local/share/applications
cp nbfc-fan-control.svg ~/.local/share/icons/hicolor/scalable/apps/nbfc-fan-control.svg

cat << EOF > ~/.local/share/applications/nbfc-fan-control.desktop
[Desktop Entry]
Version=1.0
Type=Application
Name=NBFC Fan Control
Comment=Controlar ventoinhas do notebook via NBFC
Exec=/usr/bin/python3 $(pwd)/fan_control.py
Icon=nbfc-fan-control
Terminal=false
Categories=System;Utility;
StartupWMClass=nbfc-fan-control
EOF
```
