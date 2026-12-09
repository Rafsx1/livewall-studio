# LiveWall Studio — v0.10.0

Programa de **papéis de parede animados (vídeo)** para Windows, com código próprio,
inspirado no fluxo de apps como o da foto: biblioteca de vídeos em grade,
playlist, música de fundo e configurações.

## Como usar no seu PC (Windows 10/11)

1. Extraia o zip.
2. Dê dois cliques em **`INICIAR.bat`** — ele instala o que precisa (Python +
   PySide6) e abre o programa.
   - Se o Python não estiver instalado, instale de https://www.python.org/downloads/
     marcando **"Add python.exe to PATH"**.
3. (Opcional) Para virar um `.exe` único: dois cliques em **`CRIAR_EXE.bat`**
   e use o arquivo `dist\LiveWallStudio.exe`.

> Dica: instale também o **ffmpeg** (https://ffmpeg.org) para o programa gerar
> as miniaturas dos vídeos automaticamente. Sem ele, os cartões aparecem sem foto,
> mas tudo funciona.

## O que ele faz

- **Live Wallpapers:** grade/lista de vídeos com busca e ordenação; clique num
  vídeo e ele vira seu papel de parede animado na hora (janela de vídeo atrás
  dos ícones, técnica WorkerW do Windows), em loop.
- **Add zip files:** importa pacotes `.zip` e `.mlw` (extrai os vídeos de dentro)
  e vídeos soltos (`.mp4`, `.webm`, `.mkv`, `.avi`, `.mov`).
- **Source Folders:** aponta pastas do PC e importa todos os vídeos delas.
- **Playlist:** marque "In playlist" e use ⏮/⏭ para trocar; dá pra girar
  sozinho a cada X minutos (Settings).
- **Screens:** mesmo wallpaper em todas as telas (v0.1).
- **Music / Mini MP3 Player:** adicione `.mp3` e toque junto com o wallpaper,
  com play/pausa, anterior/próxima e volume na barra inferior.
- **Screensaver:** prévia em tela cheia do wallpaper atual.
- **Settings:** Energy Saver (pausa sozinho quando um jogo/app está em tela
  cheia), iniciar com o Windows, tempo de rotação da playlist.
- Tudo fica salvo em `%APPDATA%\LiveWallStudio` (biblioteca, músicas e
  configurações) e o wallpaper ativo volta sozinho ao reabrir o programa.

## Observação honesta

Este programa foi desenvolvido e testado na parte de lógica/biblioteca em
ambiente Linux; a parte que cola o vídeo na área de trabalho usa APIs do
Windows e só roda no Windows — é lá que ele deve ser usado. Se algo não
funcionar no seu PC, me mande um print do erro que eu corrijo.

## Estrutura

- `livewall.py` — o programa inteiro (interface PySide6 + lógica).
- `requirements.txt` — dependência (PySide6).
- `INICIAR.bat` / `CRIAR_EXE.bat` — atalhos de instalação/uso no Windows.

## Programa instalável + atualizações automáticas (v0.2.0)

### Gerar o instalável
1. Dois cliques em **`CRIAR_INSTALADOR.bat`** (ele instala o Inno Setup sozinho,
   se precisar). Ele gera duas coisas na pasta `dist`:
   - `LiveWallStudio.exe` — o programa;
   - **`LiveWallStudio-Setup.exe`** — o instalador que você distribui: a pessoa
     abre, clica em Avançar e o programa entra no Menu Iniciar, com atalho
     opcional na área de trabalho, opção de iniciar com o Windows e
     desinstalador, igual a qualquer programa profissional.
2. Observação: sem um certificado pago de assinatura de código, o Windows pode
   mostrar um aviso do SmartScreen na primeira abertura ("Mais informações →
   Executar assim mesmo"). É normal para programas independentes.

### Como funcionam as atualizações automáticas
O programa, ao abrir, lê um arquivinho **`versao.json`** hospedado na internet
(endereço configurado em `URL_VERSAO`, no início do `livewall.py`). Se a versão
lá for maior que a instalada, ele avisa o usuário, baixa o novo `.exe` com
barra de progresso, troca o arquivo e reabre já atualizado. Nas Settings há o
botão "Verificar atualizações agora".

### Publicar uma atualização (passo a passo)
1. Crie um repositório **grátis no GitHub** (ex.: `livewall-studio`) — é lá que
   os arquivos ficam hospedados.
2. Coloque o `versao.json` do projeto no repositório e troque `SEU_USUARIO`
   pela sua conta nos dois lugares: `livewall.py` (`URL_VERSAO`) e
   `versao.json` (`url`). (Me peça que eu ajusto pra você.)
3. A cada nova versão: mude `VERSAO` no `livewall.py`, rode
   `CRIAR_INSTALADOR.bat`, crie um **Release** no GitHub anexando o novo
   `LiveWallStudio.exe` e atualize o `versao.json` com o número e o link novo.
4. Pronto: quem tem o programa instalado recebe o aviso de atualização ao abrir.
