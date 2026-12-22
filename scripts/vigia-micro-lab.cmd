@echo off
rem Vigia diario da primeira medicao do micro_lab (E-11).
rem Agendado no Task Scheduler como "CryptoXbot Micro Lab" (08:00).
rem Raiz do repo = pasta acima deste script; Python = BXBOT_PYTHON ou o do PATH.
rem (Antes: caminhos absolutos da maquina do operador, versionados em repo publico.)
cd /d "%~dp0.."
if not defined BXBOT_PYTHON set "BXBOT_PYTHON=python"
"%BXBOT_PYTHON%" research\medir_quando_pronto.py >> logs\micro_vigia.log 2>&1
