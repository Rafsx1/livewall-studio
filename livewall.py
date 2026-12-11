# LiveWall Studio — papéis de parede animados (vídeo) para Windows
# Programa próprio, inspirado no fluxo de apps de live wallpaper:
# biblioteca de vídeos, playlist, aplicar na área de trabalho, música e configurações.
# Requer: Windows 10/11 + Python 3.11+ + PySide6  (veja o README)

import json
import os
# Motor de vídeo UNIVERSAL (FFmpeg, já vem dentro do PySide6): lê os formatos
# que o player padrão do Windows não consegue (HEVC/H.265, VP9, MKV, WebM...) —
# é assim que o app oficial toca os arquivos .mlw desse site.
def _motor_video():
    # So usa o FFmpeg se as DLLs dele existirem DE VERDADE neste PC/instalação;
    # se faltarem, o Qt nem abriria — nesse caso fica o motor padrão do Windows.
    try:
        import importlib.util
        spec = importlib.util.find_spec("PySide6")
        if spec and spec.submodule_search_locations:
            import glob
            for raiz in spec.submodule_search_locations:
                if glob.glob(os.path.join(raiz, "**", "avcodec*.dll"), recursive=True):
                    return "ffmpeg"
    except Exception:
        pass
    return None

_backend_escolhido = _motor_video()
if _backend_escolhido:
    os.environ.setdefault("QT_MEDIA_BACKEND", "ffmpeg")
try:
    with open(os.path.join(DADOS, "ultimo-erro.txt"), "a", encoding="utf-8") as _f:
        _f.write(f"[motor] backend={_backend_escolhido or 'padrao-windows'} qt_media_backend={os.environ.get('QT_MEDIA_BACKEND')}\n")
except Exception:
    pass
import shutil
import subprocess
import sys
import zipfile

APP_NOME = "LiveWall Studio"
EXTS_VIDEO = {".mp4", ".webm", ".mkv", ".avi", ".mov", ".wmv"}
EXTS_MUSICA = {".mp3", ".wav", ".ogg", ".m4a"}

VERSAO = "0.12.1"
# Endereço onde o programa procura novidades (arquivo versao.json hospedado por voce).
# Troque pela URL real (ex.: GitHub) - veja o README, secao de atualizacoes automaticas.
URL_VERSAO = os.environ.get("LIVEWALL_UPDATE_URL",
    "https://raw.githubusercontent.com/Rafsx1/livewall-studio/main/versao.json")
URL_CATALOGO = os.environ.get("LIVEWALL_CATALOGO_URL",
    "https://raw.githubusercontent.com/Rafsx1/livewall-studio/main/catalogo.json")

# ---------------------------------------------------------------- pastas/dados
def pasta_dados():
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    p = os.path.join(base, "LiveWallStudio")
    os.makedirs(os.path.join(p, "wallpapers"), exist_ok=True)
    os.makedirs(os.path.join(p, "thumbs"), exist_ok=True)
    os.makedirs(os.path.join(p, "musicas"), exist_ok=True)
    return p

DADOS = pasta_dados()
ARQ_ESTADO = os.path.join(DADOS, "estado.json")

def estado_padrao():
    return {
        "wallpapers": [],        # {id, nome, caminho, thumb, na_playlist, adicionado_em}
        "pastas_fonte": [],      # pastas monitoradas (só leitura)
        "atual_id": None,
        "pausado": False,
        "volume": 60,
        "musica_atual": None,
        "config": {
            "economia_energia": True,       # pausa com app em tela cheia / bateria
            "iniciar_com_windows": False,
            "girar_playlist_min": 0,        # 0 = não girar sozinho
            "modo_telas": "same",           # mesmo wallpaper em todas as telas
            "tema": "black",                # black = BLACK Ninja (aprovado) | roxo = clássico
            "idioma": "pt",                 # pt = Português (padrão) | en = English
            "marca_dagua": True,            # ninja grande transparente no fundo
            "marca_forca": 30,              # força da marca d'água (5 a 60)
        },
    }

def carregar_estado():
    try:
        with open(ARQ_ESTADO, "r", encoding="utf-8") as f:
            e = json.load(f)
        base = estado_padrao()
        base.update(e)
        base["config"] = {**estado_padrao()["config"], **e.get("config", {})}
        for w in base["wallpapers"]:
            w.setdefault("favorito", False)
            w.setdefault("etiquetas", [])
        return base
    except Exception:
        return estado_padrao()

def salvar_estado(e):
    with open(ARQ_ESTADO, "w", encoding="utf-8") as f:
        json.dump(e, f, ensure_ascii=False, indent=1)

# ---------------------------------------------------------------- biblioteca
def gerar_thumb(video, destino):
    """Miniatura do vídeo SEM depender de programas externos:
    1º tenta o ffmpeg (se estiver instalado); 2º gera com o próprio
    Qt Multimedia (QMediaPlayer + QVideoSink) — funciona no programa já
    compilado, sem instalar nada."""
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg:
        try:
            subprocess.run(
                [ffmpeg, "-y", "-ss", "00:00:02", "-i", video, "-frames:v", "1",
                 "-vf", "scale=480:-1", destino],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30)
            if os.path.exists(destino) and os.path.getsize(destino) > 0:
                return destino
        except Exception:
            pass
    try:
        from PySide6.QtCore import QEventLoop, QTimer, QUrl
        from PySide6.QtMultimedia import QMediaPlayer, QVideoSink
        player = QMediaPlayer()
        sink = QVideoSink()
        player.setVideoSink(sink)
        loop = QEventLoop()
        estado = {"ok": False}

        def ao_frame(frame):
            if estado["ok"] or not frame.isValid():
                return
            img = frame.toImage()
            if not img.isNull() and img.save(destino, "JPG"):
                estado["ok"] = True
                loop.quit()

        sink.videoFrameChanged.connect(ao_frame)
        player.setSource(QUrl.fromLocalFile(video))
        player.setPosition(1500)
        player.play()
        QTimer.singleShot(6000, loop.quit)
        loop.exec()
        player.stop()
        return destino if estado["ok"] else None
    except Exception:
        return None

def _assinatura(caminho, inicio, qtd):
    try:
        with open(caminho, "rb") as f:
            f.seek(inicio)
            return f.read(qtd)
    except Exception:
        return b""

def _eh_zip(caminho):
    return _assinatura(caminho, 0, 4) == b"PK\x03\x04"

def _eh_video_mp4(caminho):
    # arquivos .mlw de sites de wallpaper costumam ser o proprio video disfarcado:
    # detecta o formato real pelo conteudo, nao pela extensao
    if _assinatura(caminho, 4, 4) == b"ftyp":
        return ".mp4"   # MP4 / MOV / M4V
    if _assinatura(caminho, 0, 4) == b"\x1a\x45\xdf\xa3":
        return ".webm"  # WebM / MKV
    if _assinatura(caminho, 0, 4) == b"RIFF" and _assinatura(caminho, 8, 4) == b"AVI ":
        return ".avi"   # AVI
    if _assinatura(caminho, 0, 4) == bytes([0x30, 0x26, 0xB2, 0x75]):
        return ".wmv"   # WMV / ASF
    if _assinatura(caminho, 0, 3) == b"FLV":
        return ".flv"   # FLV
    return None

PROTEGIDOS = []  # nomes de arquivos .mlw protegidos (MLW.VIDEO) achados na importação

def importar_arquivo(estado, caminho, copiar=True):
    """Adiciona um vídeo (ou vídeos dentro de .zip/.mlw) à biblioteca. Retorna quantos entraram."""
    import time
    adicionados = 0
    ext = os.path.splitext(caminho)[1].lower()
    # Arquivos do site MyLiveWallpapers começam com "MLW.VIDEO": o conteúdo é
    # CRIPTOGRAFADO pelo site e só o aplicativo oficial deles consegue tocar.
    # Nenhum outro player abre (nem VLC, nem Windows) — avisar em vez de importar.
    try:
        with open(caminho, "rb") as _f:
            if _f.read(9) == b"MLW.VIDEO":
                PROTEGIDOS.append(os.path.basename(caminho))
                return 0
    except Exception:
        pass

    def _add(origem, nome):
        nonlocal adicionados
        # SEMPRE copia pra biblioteca: arquivo LOCAL com nome limpo.
        # Apontar direto pra pasta de origem (ex.: Área de Trabalho) faz o
        # player do Qt recusar com "Could not open file".
        destino = os.path.join(DADOS, "wallpapers", os.path.basename(origem))
        if os.path.abspath(origem) != os.path.abspath(destino):
            base, e2 = os.path.splitext(destino)
            n = 1
            while os.path.exists(destino):
                destino = f"{base}_{n}{e2}"; n += 1
            shutil.copy2(origem, destino)
        if any(w["caminho"] == destino for w in estado["wallpapers"]):
            return
        wid = str(int(time.time() * 1000)) + str(adicionados)
        thumb = os.path.join(DADOS, "thumbs", wid + ".jpg")
        try:
            thumb_ok = gerar_thumb(destino, thumb)
        except Exception:
            thumb_ok = None
        estado["wallpapers"].append({
            "id": wid, "nome": nome, "caminho": destino,
            "thumb": thumb_ok, "na_playlist": True, "favorito": False, "etiquetas": [],
            "adicionado_em": int(time.time()),
        })
        adicionados += 1

    if ext in EXTS_VIDEO:
        _add(caminho, os.path.splitext(os.path.basename(caminho))[0])
    elif ext == ".mlw" and _eh_video_mp4(caminho):
        # .mlw que no fundo e um video: copia ja com a extensao certa p/ o player ler
        nome_base = os.path.splitext(os.path.basename(caminho))[0]
        convertido = os.path.join(DADOS, "wallpapers", nome_base + _eh_video_mp4(caminho))
        if not os.path.exists(convertido):
            shutil.copy2(caminho, convertido)
        _add(convertido, nome_base)
    elif ext in {".zip", ".mlw"} and _eh_zip(caminho):
        # .mlw (arquivo de wallpaper) é um pacote zip com o vídeo dentro
        try:
            with zipfile.ZipFile(caminho) as z:
                for nome in z.namelist():
                    if os.path.splitext(nome)[1].lower() in EXTS_VIDEO:
                        alvo = os.path.join(DADOS, "wallpapers", os.path.basename(nome))
                        with z.open(nome) as src, open(alvo, "wb") as dst:
                            shutil.copyfileobj(src, dst)
                        _add(alvo, os.path.splitext(os.path.basename(nome))[0])
        except zipfile.BadZipFile:
            # nao era zip: adiciona como esta (o player tenta ler)
            _add(caminho, os.path.splitext(os.path.basename(caminho))[0])
    elif ext == ".mlw":
        # .mlw que nao e zip nem formato detectado: entra mesmo assim como .mp4
        # (muitos .mlw sao MP4 com cabecalho variado; o player tenta tocar)
        nome_base = os.path.splitext(os.path.basename(caminho))[0]
        convertido = os.path.join(DADOS, "wallpapers", nome_base + ".mp4")
        if not os.path.exists(convertido):
            shutil.copy2(caminho, convertido)
        _add(convertido, nome_base)
    return adicionados

def escanear_pasta(estado, pasta):
    total = 0
    for raiz, _dirs, arquivos in os.walk(pasta):
        for a in arquivos:
            if os.path.splitext(a)[1].lower() in EXTS_VIDEO or a.lower().endswith(".mlw"):
                total += importar_arquivo(estado, os.path.join(raiz, a), copiar=True)
    return total

# ---------------------------------------------------------------- área de trabalho (Windows)
def _achar_workerw():
    """Encontra a janela WorkerW que fica atrás dos ícones da área de trabalho."""
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    progman = user32.FindWindowW("Progman", None)
    # 0x052C pede ao Windows para criar a WorkerW do papel de parede
    user32.SendMessageTimeoutW(progman, 0x052C, 0, 0, 0, 1000, None)
    resultado = {"workerw": None, "defview": None}

    WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def enum_cb(hwnd, _lparam):
        shell = user32.FindWindowExW(hwnd, None, "SHELLDLL_DefView", None)
        if shell:
            resultado["workerw"] = user32.FindWindowExW(None, hwnd, "WorkerW", None)
            if not resultado["workerw"]:
                resultado["defview"] = shell
        return True

    user32.EnumWindows(WNDENUMPROC(enum_cb), 0)
    if resultado["workerw"]:
        return resultado["workerw"]
    if resultado.get("defview"):
        # Windows mais novos: a WorkerW pode ser a própria Progman;
        # colar na Progman também coloca o vídeo atrás dos ícones.
        return progman
    return None

def app_em_tela_cheia():
    """True se a janela em foco ocupa a tela toda (jogo/vídeo) — p/ economia de energia."""
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return False
        classe = ctypes.create_unicode_buffer(64)
        user32.GetClassNameW(hwnd, classe, 64)
        if classe.value in ("Progman", "WorkerW", "Shell_TrayWnd"):
            return False
        r = wintypes.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(r))
        tela_w = user32.GetSystemMetrics(0)
        tela_h = user32.GetSystemMetrics(1)
        return (r.right - r.left) >= tela_w and (r.bottom - r.top) >= tela_h
    except Exception:
        return False

def definir_iniciar_com_windows(ativar):
    if sys.platform != "win32":
        return
    import winreg
    chave = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                           r"Software\Microsoft\Windows\CurrentVersion\Run",
                           0, winreg.KEY_SET_VALUE)
    if ativar:
        if getattr(sys, "frozen", False):
            comando = f'"{sys.executable}" --minimizado'
        else:
            comando = f'"{sys.executable}" "{os.path.abspath(__file__)}" --minimizado'
        winreg.SetValueEx(chave, APP_NOME, 0, winreg.REG_SZ, comando)
    else:
        try:
            winreg.DeleteValue(chave, APP_NOME)
        except FileNotFoundError:
            pass
    winreg.CloseKey(chave)

# ---------------------------------------------------------------- atualizacoes automaticas
def versao_mais_nova(nova, atual):
    def partes(v):
        out = []
        for pedaco in str(v).split("."):
            digitos = "".join(c for c in pedaco if c.isdigit())
            out.append(int(digitos) if digitos else 0)
        return out
    a, b = partes(nova), partes(atual)
    a += [0] * (len(b) - len(a))
    b += [0] * (len(a) - len(b))
    return a > b

def verificar_atualizacao():
    # Retorna {versao, url, notas} se houver versao mais nova; senao None. Falha em silencio.
    import time
    import urllib.request
    try:
        url = URL_VERSAO + ("&" if "?" in URL_VERSAO else "?") + "t=" + str(int(time.time()))
        req = urllib.request.Request(url, headers={"User-Agent": "LiveWallStudio/" + VERSAO})
        with urllib.request.urlopen(req, timeout=6) as r:
            dados = json.loads(r.read().decode("utf-8"))
        if dados.get("versao") and dados.get("url") and versao_mais_nova(dados["versao"], VERSAO):
            return dados
    except Exception:
        pass
    return None

def baixar_arquivo(url, destino, progresso=None):
    # Ate 3 tentativas: se a conexao engasgar no meio (servidor nao responde,
    # rede oscila), espera 3 s e tenta de novo sozinho.
    import time
    import urllib.request
    ultimo_erro = None
    for tentativa in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "LiveWallStudio/" + VERSAO})
            with urllib.request.urlopen(req, timeout=60) as r:
                total = int(r.headers.get("Content-Length") or 0)
                lido = 0
                with open(destino, "wb") as f:
                    while True:
                        bloco = r.read(65536)
                        if not bloco:
                            break
                        f.write(bloco)
                        lido += len(bloco)
                        if progresso and total:
                            progresso(int(lido * 100 / total))
            return destino
        except Exception as e:
            ultimo_erro = e
            registrar_erro("download", f"tentativa {tentativa + 1}/3 falhou: {e}")
            time.sleep(3)
    raise ultimo_erro

def arquivo_exe_valido(caminho):
    """Confere se o download é um .exe de verdade (tamanho + assinatura MZ).
    Sem isso, um download cortado 'atualizava' para o nada, em silêncio."""
    try:
        if os.path.getsize(caminho) < 10_000_000:
            return False
        with open(caminho, "rb") as f:
            return f.read(2) == b"MZ"
    except Exception:
        return False

def aplicar_atualizacao(novo_arquivo):
    # Se o download for o INSTALADOR (Setup), ele instala por cima da versao
    # atual (mesmo AppId) e o programa reabre atualizado — biblioteca e
    # configuracoes ficam em %APPDATA% e nao sao tocadas.
    # Senao, troca o executavel atual pelo novo (modo antigo, .exe solto).
    # TUDO fica registrado em update-log.txt (+ inno-log.txt do instalador):
    # se a atualizacao falhar, o log diz exatamente em qual passo parou.
    atual = sys.executable
    script = os.path.join(DADOS, "atualizar.bat")
    log = os.path.join(DADOS, "update-log.txt")
    inno_log = os.path.join(DADOS, "inno-log.txt")
    eh_setup = "setup" in os.path.basename(novo_arquivo).lower()
    registrar_erro("update", f"aplicando {novo_arquivo} (setup={eh_setup}); exe atual: {atual}")
    with open(script, "w", encoding="utf-8") as f:
        f.write("@echo off\r\n")
        f.write('echo [%date% %time%] inicio da atualizacao >> "' + log + '"\r\n')
        f.write("timeout /t 3 /nobreak >nul 2>&1\r\n")
        f.write('taskkill /F /IM LiveWallStudio.exe >> "' + log + '" 2>&1\r\n')
        f.write("timeout /t 1 /nobreak >nul 2>&1\r\n")
        if eh_setup:
            f.write('"' + novo_arquivo + '" /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /LOG="' + inno_log + '"\r\n')
            f.write('echo codigo de saida do instalador: %ERRORLEVEL% >> "' + log + '"\r\n')
        else:
            f.write('copy /y "' + novo_arquivo + '" "' + atual + '" >nul\r\n')
            f.write('echo copia feita, codigo: %ERRORLEVEL% >> "' + log + '"\r\n')
        f.write('start "" "' + atual + '"\r\n')
        f.write('echo [%date% %time%] fim (programa reaberto) >> "' + log + '"\r\n')
        f.write('del "%~f0"\r\n')
    subprocess.Popen(["cmd", "/c", script], creationflags=0x08000000)
    os._exit(0)

# ---------------------------------------------------------------- interface (PySide6)
def _tamanho_ord(w):
    try:
        return os.path.getsize(w["caminho"])
    except Exception:
        return 0


def fmt_bytes(n):
    n = n or 0
    if n >= 1024 ** 3:
        return f"{n / 1024 ** 3:.1f}".replace(".", ",") + " GB"
    if n >= 1024 ** 2:
        return f"{n / 1024 ** 2:.1f}".replace(".", ",") + " MB"
    return f"{max(1, n // 1024)} KB"


def fmt_tamanho(caminho):
    try:
        return fmt_bytes(os.path.getsize(caminho))
    except Exception:
        return ""


def fmt_duracao(ms):
    s = int((ms or 0) // 1000)
    if s >= 3600:
        return f"{s // 3600}:{(s % 3600) // 60:02d}:{s % 60:02d}"
    return f"{s // 60}:{s % 60:02d}"


def gerar_estilo(tema):
    if tema == "black":
        # BLACK Ninja (design aprovado): preto absoluto, vermelho do capuz,
        # marca d'água do ninja atrás da grade (fundos transparentes).
        return """
QWidget { background:#000000; color:#F0F0F2; font-family:'Segoe UI',sans-serif; font-size:13px; }
QMainWindow { background:#000000; }
QPushButton { background:#0E0E0E; border:1px solid #2A2A2A; border-radius:8px; padding:7px 14px; }
QPushButton:hover { background:#1A1A1A; }
QPushButton#primario { background:#E02323; border-color:#E02323; color:white; font-weight:600; }
QPushButton#destaque { border-color:#C99A3C; color:#F2C14E; }
QPushButton#menu { text-align:left; background:transparent; border:none; padding:10px 14px; border-radius:8px; }
QPushButton#menu:hover { background:#141414; }
QPushButton#menu[ativo="true"] { background:#330D0D; color:#FF5A5A; }
QLineEdit, QComboBox { background:#0A0A0A; border:1px solid #262626; border-radius:8px; padding:8px 12px; }
QScrollArea { border:none; background:transparent; }
QLabel#titulo { font-size:20px; font-weight:700; }
QLabel#suave { color:#8E8C98; }
QFrame#cartao { background:rgba(10,10,10,235); border:1px solid #222222; border-radius:10px; }
QFrame#cartao[selecionado="true"] { border:2px solid #E02323; }
QSlider::groove:horizontal { height:5px; background:#26262E; border-radius:2px; }
QSlider::sub-page:horizontal { background:#E02323; border-radius:2px; }
QSlider::handle:horizontal { width:14px; margin:-5px 0; border-radius:7px; background:#FF5A5A; }
QCheckBox { spacing:7px; }
QWidget#fundoTransparente { background: transparent; }
QFrame#barra { background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #141416, stop:1 #0A0A0C); border:1px solid #2A2A2E; border-radius:18px; }
QPushButton#pilula { background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #F03030, stop:1 #C01414); border:none; border-radius:16px; padding:8px 18px; color:white; font-weight:700; }
QPushButton#pilula:hover { background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #FF4545, stop:1 #D81A1A); }
QPushButton#redondo { background:#17171A; border:1px solid #2E2E33; border-radius:17px; padding:0; }
QPushButton#redondo:hover { background:#232329; }
QPushButton#redondoG { background:#1D1D21; border:1px solid #34343A; border-radius:19px; padding:0; }
QPushButton#redondoG:hover { background:#28282F; }
QFrame#divisor { background:#26262B; border:none; }
"""
    return """
QWidget { background:#17171C; color:#E8E6EC; font-family:'Segoe UI',sans-serif; font-size:13px; }
QMainWindow { background:#17171C; }
QPushButton { background:#26262E; border:1px solid #34343E; border-radius:8px; padding:7px 14px; }
QPushButton:hover { background:#30303B; }
QPushButton#primario { background:#5B54A6; border-color:#5B54A6; color:white; font-weight:600; }
QPushButton#destaque { border-color:#C99A3C; color:#F2C14E; }
QPushButton#menu { text-align:left; background:transparent; border:none; padding:10px 14px; border-radius:8px; }
QPushButton#menu:hover { background:#232329; }
QPushButton#menu[ativo="true"] { background:#2E2C4A; }
QLineEdit, QComboBox { background:#202027; border:1px solid #34343E; border-radius:8px; padding:8px 12px; }
QScrollArea { border:none; }
QLabel#titulo { font-size:20px; font-weight:700; }
QLabel#suave { color:#9A97A5; }
QFrame#cartao { background:#1E1E25; border:1px solid #2C2C35; border-radius:10px; }
QFrame#cartao[selecionado="true"] { border:2px solid #7A72D6; }
QSlider::groove:horizontal { height:5px; background:#34343E; border-radius:2px; }
QSlider::handle:horizontal { width:14px; margin:-5px 0; border-radius:7px; background:#B9B4D6; }
QCheckBox { spacing:7px; }
QFrame#barra { background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #23232B, stop:1 #1B1B21); border:1px solid #34343E; border-radius:18px; }
QPushButton#pilula { background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #6C64C0, stop:1 #4E48A0); border:none; border-radius:16px; padding:8px 18px; color:white; font-weight:700; }
QPushButton#pilula:hover { background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #7A72D6, stop:1 #5B54A6); }
QPushButton#redondo { background:#26262E; border:1px solid #3A3A46; border-radius:17px; padding:0; }
QPushButton#redondo:hover { background:#30303B; }
QPushButton#redondoG { background:#2C2C36; border:1px solid #3A3A46; border-radius:19px; padding:0; }
QPushButton#redondoG:hover { background:#34343F; }
QFrame#divisor { background:#34343E; border:none; }
"""

# Traduções da interface. A fonte é o inglês (chave) -> português.
# No modo "en", usa-se a própria chave; alguns textos-fonte em PT têm
# tradução reversa em _EN. Padrão do programa: Português.
_PT = {
    "▦  Live Wallpapers": "▦  Papéis de parede",
    "▤  Library": "▤  Biblioteca",
    "Library": "Biblioteca",
    "Download by link": "Baixar por link",
    "Download": "Baixar",
    "All": "Todos",
    "Paste a Moewalls or Motionbgs link (or a direct video link)": "Cole o link do Moewalls ou Motionbgs (ou o link direto do vídeo)",
    "♪  Music": "♪  Músicas",
    "☰  Wallpaper Playlist": "☰  Playlist de papéis de parede",
    "◐  Screensaver": "◐  Protetor de tela",
    "▶  Mini MP3 Player": "▶  Mini Player MP3",
    "⚙  Settings": "⚙  Configurações",
    "Live Wallpapers": "Papéis de parede animados",
    "Music": "Músicas",
    "Wallpaper Playlist": "Playlist de papéis de parede",
    "Screensaver": "Protetor de tela",
    "Mini MP3 Player": "Mini Player MP3",
    "Settings": "Configurações",
    "⇩ Add zip files": "⇩ Adicionar arquivos zip",
    "⇩ Source Folders": "⇩ Pastas de origem",
    "⇩ Screens": "⇩ Telas",
    "Screens": "Telas",
    "Search wallpapers": "Buscar papéis de parede",
    "Newest first": "Mais recentes primeiro",
    "Oldest first": "Mais antigos primeiro",
    "Name A–Z": "Nome A–Z",
    "Grid": "Grade",
    "List": "Lista",
    "Now showing:": "Mostrando agora:",
    "On screen": "Na tela",
    "In playlist": "Na playlist",
    "Remove": "Remover",
    "Duration: shortest first": "Duração: mais curta primeiro",
    "Duration: longest first": "Duração: mais longa primeiro",
    "Size: smallest first": "Tamanho: menor primeiro",
    "Size: largest first": "Tamanho: maior primeiro",
    "No wallpaper applied yet — click a video below.": "Nenhum papel de parede aplicado ainda — clique em um vídeo abaixo.",
    "Open the Music tab": "Abrir a aba Músicas",
    "Use the bottom bar: ▶ Play music, ⏮ ⏭ to change tracks and the volume control.": "Use a barra inferior da janela: ▶ Tocar música, ⏮ ⏭ para trocar de faixa e o controle de volume.",
}
_EN = {
    "⏸ Pausar papel de parede": "⏸ Pause wallpaper",
    "Pausar papel de parede": "Pause wallpaper",
    "Continuar papel de parede": "Resume wallpaper",
    "▶ Continuar papel de parede": "▶ Resume wallpaper",
    "Nenhum papel de parede aplicado": "No wallpaper applied",
    "Energy Saver — pausar o wallpaper quando um jogo/app estiver em tela cheia": "Energy Saver — pause the wallpaper when a game/app is fullscreen",
    "Iniciar com o Windows": "Start with Windows",
    "Trocar o wallpaper da playlist a cada (min, 0 = desligado):": "Rotate the playlist wallpaper every (min, 0 = off):",
    "Pastas de origem: ": "Source folders: ",
    "nenhuma": "none",
    "Salvar configurações": "Save settings",
    "Versão instalada: ": "Installed version: ",
    "🔄 Verificar atualizações agora": "🔄 Check for updates now",
    "Configurações salvas.": "Settings saved.",
}

def montar_interface():
    from PySide6.QtCore import Qt, QTimer, QUrl, QSize, QObject, Signal, QEvent
    from PySide6.QtGui import QPixmap, QIcon
    from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput
    from PySide6.QtMultimediaWidgets import QVideoWidget
    from PySide6.QtWidgets import (
        QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QGridLayout,
        QPushButton, QLabel, QLineEdit, QComboBox, QScrollArea, QFrame, QFileDialog,
        QSlider, QCheckBox, QSpinBox, QMessageBox, QStackedWidget, QSizePolicy, QProgressDialog, QStackedLayout,
        QSystemTrayIcon, QMenu, QInputDialog, QGraphicsOpacityEffect, QSpacerItem)

    estado = carregar_estado()

    def T(s):
        # Traduz um texto da interface conforme o idioma salvo.
        if estado["config"].get("idioma", "pt") == "pt":
            return _PT.get(s, s)
        return _EN.get(s, s)

    def _icone_desenhado(tipo, cor="#FFFFFF", tam=36):
        # Ícones LIMPOS desenhados à mão (play, pausa, anterior, próximo, som):
        # nada de emoji colorido do Windows — visual profissional e igual
        # em qualquer PC.
        from PySide6.QtGui import QPainter, QColor, QPen, QBrush, QPolygonF
        from PySide6.QtCore import QPointF
        px = QPixmap(tam, tam); px.fill(Qt.GlobalColor.transparent)
        p = QPainter(px); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setBrush(QBrush(QColor(cor))); p.setPen(Qt.PenStyle.NoPen)
        c = tam / 2.0
        if tipo == "pausa":
            p.drawRoundedRect(int(c - 8), int(c - 8), 6, 16, 2, 2)
            p.drawRoundedRect(int(c + 2), int(c - 8), 6, 16, 2, 2)
        elif tipo == "play":
            p.drawPolygon(QPolygonF([QPointF(c - 6, c - 8), QPointF(c - 6, c + 8), QPointF(c + 8, c)]))
        elif tipo == "anterior":
            p.drawRoundedRect(int(c - 10), int(c - 8), 3, 16, 1, 1)
            p.drawPolygon(QPolygonF([QPointF(c + 9, c - 8), QPointF(c + 9, c + 8), QPointF(c - 4, c)]))
        elif tipo == "proximo":
            p.drawPolygon(QPolygonF([QPointF(c - 9, c - 8), QPointF(c - 9, c + 8), QPointF(c + 4, c)]))
            p.drawRoundedRect(int(c + 7), int(c - 8), 3, 16, 1, 1)
        elif tipo == "som":
            p.drawPolygon(QPolygonF([QPointF(c - 10, c - 3), QPointF(c - 5, c - 3), QPointF(c + 1, c - 8),
                                     QPointF(c + 1, c + 8), QPointF(c - 5, c + 3), QPointF(c - 10, c + 3)]))
            p.setBrush(Qt.BrushStyle.NoBrush)
            caneta = QPen(QColor(cor)); caneta.setWidth(2); caneta.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(caneta)
            p.drawArc(int(c + 1), int(c - 6), 9, 12, -55 * 16, 110 * 16)
            p.drawArc(int(c + 3), int(c - 10), 14, 20, -55 * 16, 110 * 16)
        p.end()
        return QIcon(px)

    # ---------------- player da área de trabalho ----------------
    class PlayerDesktop(QWidget):
        """Janela de vídeo colada atrás dos ícones (WorkerW) no Windows.
        Fica separada da janela principal: NÃO é filha dela, senão o Windows
        agrupa as duas e o vídeo aparece dentro do programa em vez do desktop."""
        def __init__(self):
            super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnBottomHint)
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, False)
            lay = QVBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0)
            self.video = QVideoWidget(self); lay.addWidget(self.video)
            self.audio = QAudioOutput()
            self.player = QMediaPlayer(self)
            self.player.setVideoOutput(self.video)
            self.player.setAudioOutput(self.audio)
            self.player.setLoops(QMediaPlayer.Loops.Infinite)

        def aplicar(self, caminho, volume):
            self.player.setSource(QUrl.fromLocalFile(caminho))
            self.audio.setVolume(volume / 100.0)
            self.player.play()
            self.show()
            self._ultimo_erro = None
            if sys.platform == "win32":
                import ctypes
                tela = QApplication.primaryScreen().geometry()
                self.move(0, 0)
                self.resize(tela.width(), tela.height())
                workerw = None
                for _tentativa in range(3):
                    workerw = _achar_workerw()
                    if workerw:
                        break
                if workerw:
                    ctypes.windll.user32.SetParent(int(self.winId()), workerw)
                    self.move(0, 0)
                    self.resize(tela.width(), tela.height())
                else:
                    # Sem WorkerW: cobre a tela atrás de tudo (StaysOnBottom) —
                    # o vídeo aparece ao minimizar as janelas.
                    self._ultimo_erro = "workerw"
            # diagnóstico: codec do arquivo (o Qt usa os codecs do Windows)
            self._erro_codec = None
            def _ao_erro(_erro, texto):
                self._erro_codec = texto
                registrar_erro("desktop", f"{_erro} | {texto}")
                try:
                    registrar_erro("desktop-caminho", self.player.source().toLocalFile())
                except Exception:
                    pass
            try:
                self.player.errorOccurred.disconnect()
            except Exception:
                pass
            self.player.errorOccurred.connect(_ao_erro)

        def pausar(self, pausar):
            if pausar:
                self.player.pause()
            elif self.player.source().isValid():
                self.player.play()

    # ---------------- janela principal ----------------
    class _SinaisUpdate(QObject):
        progresso = Signal(int)
        pronto = Signal(str)
        erro = Signal(str)

    class _SinaisChecagem(QObject):
        # A checagem roda numa thread; o AVISO precisa voltar pra tela por
        # sinal (QTimer.singleShot vindo de outra thread nao dispara —
        # foi o defeito que escondia o aviso de atualizacao na abertura).
        achou = Signal(dict)

    class _SinaisBiblio(QObject):
        catalogo = Signal(object)
        foto = Signal(str, str)
        link = Signal(str, str)
        erro = Signal(str)

    class FiltroHover(QObject):
        """Toca a prévia do cartão só com o mouse por cima (performance):
        sem hover, o cartão mostra a foto parada do vídeo."""
        def __init__(self):
            super().__init__()
            self.mapa = {}

        def registrar(self, widget, player, pilha, fundo, video):
            self.mapa[id(widget)] = (player, pilha, fundo, video)
            widget.installEventFilter(self)

        def eventFilter(self, obj, evento):
            dados = self.mapa.get(id(obj))
            if not dados:
                return False
            player, pilha, fundo, video = dados
            if evento.type() == QEvent.Type.Enter:
                pilha.setCurrentWidget(video)
                player.play()
            elif evento.type() == QEvent.Type.Leave:
                player.pause()
                pilha.setCurrentWidget(fundo)
            return False

    class Janela(QMainWindow):
        def __init__(self):
            super().__init__()
            self.setWindowTitle(APP_NOME)
            _icone = caminho_icone()
            if _icone:
                self.setWindowIcon(QIcon(_icone))
            self.resize(1180, 760)
            self.estado = estado
            self.player_desktop = PlayerDesktop()
            self.modo_grade = True
            self.pagina = "wallpapers"

            self._sinais_checagem = _SinaisChecagem()
            self._sinais_checagem.achou.connect(self._oferecer_update)
            self._sinais_biblio = _SinaisBiblio()
            self._sinais_vivos = []
            self._sinais_biblio.catalogo.connect(self._catalogo_recebido)
            self._sinais_biblio.foto.connect(self._biblio_foto)
            self._sinais_biblio.link.connect(self._link_resolvido)
            self._sinais_biblio.erro.connect(self._biblio_erro)
            self._catalogo = None
            self._biblio_categoria = "Todos"
            self._biblio_fotos = {}
            # pré-visualizações animadas dos cartões
            self._previews = []
            self._fundos = {}
            self._hover = FiltroHover()
            # player de música
            self.audio_musica = QAudioOutput()
            self.player_musica = QMediaPlayer(self)
            self.player_musica.setAudioOutput(self.audio_musica)
            self.player_musica.mediaStatusChanged.connect(self._musica_fim)

            raiz = QWidget(); self.setCentralWidget(raiz)
            h = QHBoxLayout(raiz); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(0)
            h.addWidget(self._montar_menu())
            direita = QWidget(); self._direita = direita; v = QVBoxLayout(direita)
            v.setContentsMargins(0, 0, 0, 0); v.setSpacing(0)
            self.stack = QStackedWidget(); self.stack.setObjectName("fundoTransparente")
            v.addWidget(self.stack, 1)
            v.addWidget(self._montar_barra_inferior())
            h.addWidget(direita, 1)

            self.paginas = {
                "wallpapers": self._pagina_wallpapers(),
                "biblioteca": self._pagina_biblioteca(),
                "musica": self._pagina_musica(),
                "playlist": self._pagina_playlist(),
                "screensaver": self._pagina_screensaver(),
                "player": self._pagina_miniplayer(),
                "config": self._pagina_config(),
            }
            for nome, w in self.paginas.items():
                self.stack.addWidget(w)
            # marca d'água: o ninja GRANDE e transparente atrás da grade
            self._marca_pix = None
            self.marca = QLabel(direita)
            self.marca.setScaledContents(True)
            _ic2 = caminho_icone()
            if _ic2:
                self._marca_pix = QPixmap(_ic2)
                self.marca.setPixmap(self._marca_pix)
            self._efeito_marca = QGraphicsOpacityEffect(self.marca)
            self.marca.setGraphicsEffect(self._efeito_marca)
            self.marca.hide()
            self.ir_para("wallpapers")
            self._aplicar_tema()

            # retoma o wallpaper que estava ativo
            atual = self._atual()
            if atual and os.path.exists(atual["caminho"]):
                self.player_desktop.aplicar(atual["caminho"], self.estado["volume"])
                self.player_desktop.pausar(self.estado["pausado"])

            # iniciar com o Windows LIGADO (pedido do usuário): registra a
            # abertura automática; junto com a retomada acima, o wallpaper
            # volta sozinho quando o PC liga, sem clicar em nada.
            if not self.estado["config"].get("iniciar_com_windows"):
                self.estado["config"]["iniciar_com_windows"] = True
                self._salvar()
            try:
                definir_iniciar_com_windows(True)
            except Exception:
                pass

            # timers: rotação da playlist + economia de energia
            self.timer_giro = QTimer(self); self.timer_giro.timeout.connect(self._girar_playlist)
            self._reconfig_timer()
            self.timer_energia = QTimer(self); self.timer_energia.timeout.connect(self._checar_energia)
            self.timer_energia.start(3000)
            self._energia_pausou = False
            QTimer.singleShot(5000, self._checar_update_inicio)

            # bandeja do relogio: fechar a janela esconde o programa na
            # bandeja (o wallpaper continua); o ninja fica ao lado do relogio.
            self._sair_de_verdade = False
            self.tray = None
            if QSystemTrayIcon.isSystemTrayAvailable():
                self.tray = QSystemTrayIcon(self)
                _ic = caminho_icone()
                if _ic:
                    self.tray.setIcon(QIcon(_ic))
                self.tray.setToolTip(APP_NOME)
                _menu = QMenu()
                _abrir = _menu.addAction("Abrir " + APP_NOME)
                _abrir.triggered.connect(self._mostrar_da_bandeja)
                self._acao_pausar_tray = _menu.addAction(T("⏸ Pausar papel de parede"))
                self._acao_pausar_tray.triggered.connect(self._alternar_pausa)
                _menu.aboutToShow.connect(self._atualizar_menu_tray)
                _menu.addSeparator()
                _sair = _menu.addAction("Sair")
                _sair.triggered.connect(self._sair)
                self.tray.setContextMenu(_menu)
                self.tray.activated.connect(self._tray_clicado)
                self.tray.show()

        # ---------- menu lateral ----------
        def _montar_menu(self):
            menu = QWidget(); menu.setFixedWidth(180)
            v = QVBoxLayout(menu); v.setContentsMargins(10, 14, 10, 14)
            topo = QHBoxLayout()
            _icone = caminho_icone()
            if _icone:
                logo = QLabel()
                logo.setPixmap(QPixmap(_icone).scaled(36, 36, Qt.AspectRatioMode.KeepAspectRatio,
                                                      Qt.TransformationMode.SmoothTransformation))
                topo.addWidget(logo)
            titulo = QLabel(APP_NOME); titulo.setStyleSheet("font-weight:700;font-size:14px;")
            topo.addWidget(titulo); topo.addStretch(1)
            v.addLayout(topo); v.addSpacing(14)
            self.botoes_menu = {}
            for nome, rotulo in [("wallpapers", "▦  Live Wallpapers"), ("biblioteca", "▤  Library"), ("musica", "♪  Music"),
                                 ("playlist", "☰  Wallpaper Playlist"), ("screensaver", "◐  Screensaver"),
                                 ("player", "▶  Mini MP3 Player"), ("config", "⚙  Settings")]:
                b = QPushButton(T(rotulo)); b.setObjectName("menu")
                b.clicked.connect(lambda _=False, n=nome: self.ir_para(n))
                v.addWidget(b); self.botoes_menu[nome] = b
            v.addStretch(1)
            info = QLabel("LiveWall Studio v" + VERSAO + "\nSeus vídeos ficam no seu PC.")
            info.setObjectName("suave"); info.setWordWrap(True)
            v.addWidget(info)
            return menu

        def _atualizar_menu_tray(self):
            if getattr(self, "_acao_pausar_tray", None) is not None:
                self._acao_pausar_tray.setText(
                    T("▶ Continuar papel de parede") if self.estado["pausado"] else T("⏸ Pausar papel de parede"))

        def _tray_clicado(self, motivo):
            if motivo == QSystemTrayIcon.ActivationReason.DoubleClick:
                self._mostrar_da_bandeja()

        def _mostrar_da_bandeja(self):
            self.showNormal()
            self.raise_()
            self.activateWindow()

        def _sair(self):
            self._sair_de_verdade = True
            QApplication.instance().quit()

        def closeEvent(self, evento):
            if self.tray is not None and not self._sair_de_verdade:
                evento.ignore()
                self.hide()
                if not self.estado["config"].get("avisou_bandeja"):
                    self.estado["config"]["avisou_bandeja"] = True
                    self._salvar()
                    self.tray.showMessage(APP_NOME,
                        "Continuo rodando aqui na bandeja, ao lado do relogio. "
                        "Clique duas vezes no ninja para abrir de novo.",
                        QSystemTrayIcon.MessageIcon.Information, 5000)
            else:
                super().closeEvent(evento)

        def resizeEvent(self, evento):
            super().resizeEvent(evento)
            self._posicionar_marca()

        def _posicionar_marca(self):
            if not hasattr(self, "marca") or not hasattr(self, "stack"):
                return
            g = self.stack.geometry()
            lado = int(g.height() * 1.02)
            if lado <= 0:
                return
            x = g.x() + g.width() - lado + int(lado * 0.08)
            y = g.y() + int(g.height() * 0.02)
            self.marca.setGeometry(x, y, lado, lado)

        def _aplicar_tema(self):
            tema = self.estado["config"].get("tema", "black")
            app = QApplication.instance()
            if app is not None:
                app.setStyleSheet(gerar_estilo(tema))
            black = tema == "black"
            try:
                self.scroll.viewport().setStyleSheet("background:transparent;" if black else "")
            except Exception:
                pass
            visivel = bool(black and self.estado["config"].get("marca_dagua", True)
                           and self._marca_pix is not None)
            self._efeito_marca.setOpacity(self.estado["config"].get("marca_forca", 30) / 100.0)
            self.marca.setVisible(visivel)
            if visivel:
                self.marca.lower()
                QTimer.singleShot(0, self._posicionar_marca)

        def _tema_mudou(self, idx):
            self.estado["config"]["tema"] = "black" if idx == 0 else "roxo"
            self._salvar(); self._aplicar_tema(); self._render_grade()

        def _marca_mudou(self, ligado):
            self.estado["config"]["marca_dagua"] = bool(ligado)
            self._salvar(); self._aplicar_tema()

        def _idioma_mudou(self, idx):
            self.estado["config"]["idioma"] = "pt" if idx == 0 else "en"
            self._salvar()
            QMessageBox.information(self, APP_NOME,
                "Idioma salvo! Feche e abra o programa para ver a mudança.\n"
                "Language saved! Close and reopen the app to see the change.")

        def _marca_forca_mudou(self, valor):
            self.estado["config"]["marca_forca"] = int(valor)
            self._salvar(); self._aplicar_tema()

        def changeEvent(self, evento):
            super().changeEvent(evento)
            if evento.type() == QEvent.Type.WindowStateChange and self.isMinimized():
                for _p in self._previews:
                    try:
                        _p.pause()
                    except Exception:
                        pass

        def ir_para(self, nome):
            self.pagina = nome
            self.stack.setCurrentWidget(self.paginas[nome])
            for n, b in self.botoes_menu.items():
                b.setProperty("ativo", "true" if n == nome else "false")
                b.style().unpolish(b); b.style().polish(b)
            if nome == "wallpapers":
                self._render_grade()
            elif nome == "biblioteca":
                if self._catalogo is None:
                    self._carregar_catalogo()
            elif nome == "playlist":
                self._render_playlist()
            elif nome == "musica":
                self._render_musicas()

        # ---------- utilidades ----------
        def _atual(self):
            for w in self.estado["wallpapers"]:
                if w["id"] == self.estado["atual_id"]:
                    return w
            return None

        def _salvar(self):
            salvar_estado(self.estado)

        def _reconfig_timer(self):
            minutos = self.estado["config"]["girar_playlist_min"]
            self.timer_giro.stop()
            if minutos > 0:
                self.timer_giro.start(minutos * 60 * 1000)

        def _girar_playlist(self):
            lista = [w for w in self.estado["wallpapers"] if w["na_playlist"]]
            if len(lista) < 2:
                return
            atual = self._atual()
            idx = lista.index(atual) if atual in lista else -1
            self.aplicar_wallpaper(lista[(idx + 1) % len(lista)])

        def _checar_energia(self):
            if not self.estado["config"]["economia_energia"] or self.estado["pausado"]:
                return
            cheio = app_em_tela_cheia()
            if cheio and not self._energia_pausou:
                self.player_desktop.pausar(True); self._energia_pausou = True
            elif not cheio and self._energia_pausou:
                self.player_desktop.pausar(False); self._energia_pausou = False

        def aplicar_wallpaper(self, w):
            self.estado["atual_id"] = w["id"]
            self.estado["pausado"] = False
            self.player_desktop.aplicar(w["caminho"], self.estado["volume"])
            def _conferir():
                erro = getattr(self.player_desktop, "_erro_codec", None)
                if erro:
                    QMessageBox.warning(self, APP_NOME,
                        "O player recusou este vídeo. Motivo exato:\n\n" + str(erro) +
                        "\n\nMe manda um print DESTE aviso que eu corrijo em cima do motivo real.")
            QTimer.singleShot(1800, _conferir)
            self._salvar()
            self.lbl_atual.setText(f"🎬 {w['nome']}  ·  Mesmo em todas as telas")
            self.btn_pausar.setText(T("Pausar papel de parede"))
            self.btn_pausar.setIcon(self._ico_pausa)
            if self.pagina == "wallpapers":
                self._render_grade()

        # ---------- atualizações ----------
        def _checar_update_inicio(self):
            import threading
            def alvo():
                info = verificar_atualizacao()
                if info:
                    self._sinais_checagem.achou.emit(info)
            threading.Thread(target=alvo, daemon=True).start()

        def _verificar_manual(self):
            info = verificar_atualizacao()
            if info:
                self._oferecer_update(info)
            else:
                QMessageBox.information(self, APP_NOME, "Voce ja esta na versao mais nova (" + VERSAO + ").")

        def _oferecer_update(self, info):
            registrar_erro("update", "aviso exibido: nova versao " + str(info.get("versao")))
            resp = QMessageBox.question(self, "Atualizacao disponivel",
                "Nova versao do " + APP_NOME + ": " + str(info["versao"]) + " (voce tem a " + VERSAO + ").\n\n"
                + (info.get("notas") or "") + "\n\nBaixar e instalar agora?")
            if resp == QMessageBox.StandardButton.Yes:
                self._baixar_update(info)

        def _baixar_update(self, info):
            import threading
            destino = os.path.join(DADOS, "LiveWallStudio-Setup.exe")
            barra = QProgressDialog("Baixando a atualizacao...", "Cancelar", 0, 100, self)
            barra.setWindowTitle(APP_NOME); barra.setMinimumDuration(0); barra.setValue(0)
            sinais = _SinaisUpdate()
            # GUARDAR a referencia na janela! Sem isso o Python coleta o
            # objeto antes da entrega e o "download pronto" se perde —
            # foi o defeito que fazia baixar e nunca instalar.
            if not hasattr(self, "_sinais_vivos"):
                self._sinais_vivos = []
            self._sinais_vivos.append(sinais)
            sinais.progresso.connect(barra.setValue)
            sinais.pronto.connect(lambda caminho: self._update_baixado(caminho))
            sinais.erro.connect(lambda msg: QMessageBox.warning(self, APP_NOME, "Nao consegui baixar a atualizacao: " + msg))
            def alvo():
                try:
                    baixar_arquivo(info["url"], destino, progresso=sinais.progresso.emit)
                    sinais.pronto.emit(destino)
                except Exception as e:
                    sinais.erro.emit(str(e))
            threading.Thread(target=alvo, daemon=True).start()

        def _update_baixado(self, caminho):
            if getattr(sys, "frozen", False):
                try:
                    _tam = os.path.getsize(caminho)
                except Exception:
                    _tam = -1
                registrar_erro("update", f"download concluido: {caminho} ({_tam} bytes)")
                if not arquivo_exe_valido(caminho):
                    QMessageBox.warning(self, APP_NOME,
                        "O download da atualizacao veio incompleto ou invalido (" + str(_tam) + " bytes).\n"
                        "Nada foi instalado. Tente de novo pelo botao de verificar atualizacoes.")
                    return
                QMessageBox.information(self, APP_NOME, "Download concluido. O programa vai fechar, atualizar e abrir de novo.")
                aplicar_atualizacao(caminho)
            else:
                QMessageBox.information(self, APP_NOME,
                    "Atualizacao baixada para:\n" + caminho +
                    "\n\n(Voce esta rodando pelo codigo .py; a troca automatica vale para a versao .exe instalada.)")

        # ---------- página: wallpapers ----------
        def _pagina_wallpapers(self):
            w = QWidget(); w.setObjectName("fundoTransparente")
            v = QVBoxLayout(w); v.setContentsMargins(22, 18, 22, 12)
            topo = QHBoxLayout()
            t = QLabel(T("Live Wallpapers")); t.setObjectName("titulo"); topo.addWidget(t)
            topo.addStretch(1)
            b_zip = QPushButton(T("⇩ Add zip files")); b_zip.clicked.connect(self._adicionar_zip)
            b_pasta = QPushButton(T("⇩ Source Folders")); b_pasta.clicked.connect(self._adicionar_pasta)
            b_telas = QPushButton(T("⇩ Screens")); b_telas.setObjectName("destaque")
            b_telas.clicked.connect(lambda: QMessageBox.information(self, T("Screens"),
                "Modo atual: o mesmo wallpaper em todas as telas.\n"
                "Wallpaper diferente por monitor entra na próxima versão."))
            topo.addWidget(b_zip); topo.addWidget(b_pasta); topo.addWidget(b_telas)
            v.addLayout(topo)

            busca = QHBoxLayout()
            self.txt_busca = QLineEdit(); self.txt_busca.setPlaceholderText(T("Search wallpapers"))
            self.txt_busca.textChanged.connect(lambda _t: self._render_grade())
            self.cmb_ordem = QComboBox(); self.cmb_ordem.addItems([T("Newest first"), T("Oldest first"), T("Name A–Z"),
                T("Duration: shortest first"), T("Duration: longest first"),
                T("Size: smallest first"), T("Size: largest first")])
            self.cmb_ordem.currentIndexChanged.connect(lambda _i: self._render_grade())
            busca.addWidget(self.txt_busca, 1); busca.addWidget(self.cmb_ordem)
            self.cmb_filtro = QComboBox()
            self.cmb_filtro.currentIndexChanged.connect(lambda _i: self._render_grade())
            busca.addWidget(self.cmb_filtro)
            self.btn_grade = QPushButton(T("Grid")); self.btn_grade.setObjectName("primario")
            self.btn_lista = QPushButton(T("List"))
            self.btn_grade.clicked.connect(lambda: self._set_modo(True))
            self.btn_lista.clicked.connect(lambda: self._set_modo(False))
            busca.addWidget(self.btn_grade); busca.addWidget(self.btn_lista)
            v.addLayout(busca)

            self.lbl_mostrando = QLabel(""); self.lbl_mostrando.setObjectName("suave")
            v.addWidget(self.lbl_mostrando)

            self.scroll = QScrollArea(); self.scroll.setWidgetResizable(True)
            self.scroll.setObjectName("fundoTransparente")
            self.area_grade = QWidget(); self.area_grade.setObjectName("fundoTransparente")
            self.grid = QGridLayout(self.area_grade); self.grid.setSpacing(14)
            self.grid.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
            self.scroll.setWidget(self.area_grade)
            v.addWidget(self.scroll, 1)
            self.lbl_contagem = QLabel(""); self.lbl_contagem.setObjectName("suave")
            v.addWidget(self.lbl_contagem)
            self._atualizar_filtro_etiquetas()
            return w

        def _set_modo(self, grade):
            self.modo_grade = grade
            self.btn_grade.setObjectName("primario" if grade else "")
            self.btn_lista.setObjectName("" if grade else "primario")
            for b in (self.btn_grade, self.btn_lista):
                b.style().unpolish(b); b.style().polish(b)
            self._render_grade()

        def _atualizar_filtro_etiquetas(self):
            if not hasattr(self, "cmb_filtro"):
                return
            atual = self.cmb_filtro.currentData()
            tags = sorted({t for w in self.estado["wallpapers"]
                           for t in (w.get("etiquetas") or [])})
            self.cmb_filtro.blockSignals(True)
            self.cmb_filtro.clear()
            self.cmb_filtro.addItem("Tudo", ("tudo", None))
            self.cmb_filtro.addItem("⭐ Favoritos", ("fav", None))
            for t in tags:
                self.cmb_filtro.addItem("🏷 " + t, ("tag", t))
            for i in range(self.cmb_filtro.count()):
                if self.cmb_filtro.itemData(i) == atual:
                    self.cmb_filtro.setCurrentIndex(i)
                    break
            self.cmb_filtro.blockSignals(False)

        def _filtrados(self):
            itens = list(self.estado["wallpapers"])
            termo = self.txt_busca.text().strip().lower()
            if termo:
                itens = [w for w in itens
                         if termo in w["nome"].lower()
                         or any(termo in t.lower() for t in (w.get("etiquetas") or []))]
            filtro = self.cmb_filtro.currentData() if hasattr(self, "cmb_filtro") else None
            if filtro:
                tipo, valor = filtro
                if tipo == "fav":
                    itens = [w for w in itens if w.get("favorito")]
                elif tipo == "tag":
                    itens = [w for w in itens if valor in (w.get("etiquetas") or [])]
            ordem = self.cmb_ordem.currentIndex()
            if ordem == 0:
                itens.sort(key=lambda w: -w["adicionado_em"])
            elif ordem == 1:
                itens.sort(key=lambda w: w["adicionado_em"])
            elif ordem == 2:
                itens.sort(key=lambda w: w["nome"].lower())
            elif ordem == 3:
                itens.sort(key=lambda w: (not w.get("duracao_ms"), w.get("duracao_ms") or 0))
            elif ordem == 4:
                itens.sort(key=lambda w: -(w.get("duracao_ms") or 0))
            elif ordem == 5:
                itens.sort(key=lambda w: _tamanho_ord(w))
            elif ordem == 6:
                itens.sort(key=lambda w: -_tamanho_ord(w))
            return itens

        def _render_grade(self):
            self._atualizar_filtro_etiquetas()
            for _p in self._previews:
                try:
                    _p.stop()
                except Exception:
                    pass
            self._previews = []
            while self.grid.count():
                item = self.grid.takeAt(0)
                if item.widget():
                    item.widget().deleteLater()
            itens = self._filtrados()
            atual = self._atual()
            self.lbl_mostrando.setText(
                f"{T('Now showing:')} {atual['nome']}" if atual else T("No wallpaper applied yet — click a video below."))
            colunas = 4 if self.modo_grade else 1
            for i, w in enumerate(itens):
                self.grid.addWidget(self._cartao(w, atual and w["id"] == atual["id"]), i // colunas, i % colunas)
            if itens:
                # o espaço que sobra na janela fica EMBAIXO da grade (linha
                # elástica vazia), nunca esticando os cartões
                linhas = (len(itens) + colunas - 1) // colunas
                for r in range(64):
                    self.grid.setRowStretch(r, 0)
                self.grid.setRowStretch(linhas, 1)
                self.grid.addItem(QSpacerItem(1, 1, QSizePolicy.Policy.Minimum,
                                              QSizePolicy.Policy.Expanding), linhas, 0)
            if self.estado["config"].get("idioma", "pt") == "pt":
                self.lbl_contagem.setText(f"1–{len(itens)} de {len(itens)} vídeos")
            else:
                self.lbl_contagem.setText(f"1–{len(itens)} of {len(itens)} videos")
            if not itens:
                vazio = QLabel("Nenhum vídeo ainda.\nUse “" + T("⇩ Add zip files") + "” para importar um pacote (.zip/.mlw) "
                               "ou “" + T("⇩ Source Folders") + "” para apontar uma pasta com vídeos (.mp4, .webm…).")
                vazio.setObjectName("suave"); vazio.setWordWrap(True)
                self.grid.addWidget(vazio, 0, 0)
            # fotos dos vídeos que ainda não têm: gera uma por vez, sem travar a tela
            self._fila_thumbs = [w for w in itens
                                 if not (w.get("thumb") and os.path.exists(w["thumb"]))]
            if self._fila_thumbs:
                QTimer.singleShot(600, self._gerar_proxima_thumb)

        def _gerar_proxima_thumb(self):
            if not getattr(self, "_fila_thumbs", None):
                return
            w = self._fila_thumbs.pop(0)
            destino = os.path.join(DADOS, "thumbs", w["id"] + ".jpg")
            try:
                ok = gerar_thumb(w["caminho"], destino)
            except Exception:
                ok = None
            if ok:
                w["thumb"] = ok
                self._salvar()
                fundo = self._fundos.get(w["id"])
                if fundo is not None:
                    fundo.setText("")
                    larg, alt = (180, 96) if self.modo_grade else (200, 112)
                    fundo.setPixmap(QPixmap(ok).scaled(larg, alt, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                                       Qt.TransformationMode.SmoothTransformation))
            if self._fila_thumbs:
                QTimer.singleShot(400, self._gerar_proxima_thumb)

        def _cartao(self, w, selecionado):
            f = QFrame(); f.setObjectName("cartao")
            f.setProperty("selecionado", "true" if selecionado else "false")
            f.setFixedWidth(196 if self.modo_grade else 640)
            v = QVBoxLayout(f); v.setContentsMargins(8, 8, 8, 8)
            # Prévia ANIMADA: o próprio vídeo tocando (mudo, em loop) dentro do
            # quadrado — dá pra ver qual é cada wallpaper antes de escolher.
            larg, alt = (180, 96) if self.modo_grade else (200, 112)
            caixa = QWidget(); caixa.setFixedHeight(alt)
            pilha = QStackedLayout(caixa); pilha.setContentsMargins(0, 0, 0, 0)
            fundo = QLabel()
            if w.get("thumb") and os.path.exists(w["thumb"]):
                fundo.setPixmap(QPixmap(w["thumb"]).scaled(larg, alt, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                                           Qt.TransformationMode.SmoothTransformation))
            else:
                fundo.setText("▶  vídeo"); fundo.setAlignment(Qt.AlignmentFlag.AlignCenter)
                fundo.setStyleSheet("background:#26262E;border-radius:8px;color:#9A97A5;")
            pilha.addWidget(fundo)
            self._fundos[w["id"]] = fundo
            badge = None
            if self.modo_grade:
                badge = QLabel(caixa)
                badge.setStyleSheet("background:rgba(0,0,0,0.75);color:#FFFFFF;"
                                    "font-size:10px;font-weight:600;border-radius:4px;padding:1px 5px;")
                badge.setGeometry(180 - 50, 96 - 22, 44, 16)
                badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
                if w.get("duracao_ms"):
                    badge.setText(fmt_duracao(w["duracao_ms"]))
                else:
                    badge.hide()
                badge.raise_()
            try:
                video = QVideoWidget(caixa)
                player = QMediaPlayer(f)
                player.setVideoOutput(video)
                player.setAudioOutput(None)
                player.setLoops(QMediaPlayer.Loops.Infinite)
                # se este vídeo não tocar, volta pra foto dele (nunca caixa preta)
                player.errorOccurred.connect(lambda _e, _t, p=pilha, fd=fundo: p.setCurrentWidget(fd))
                player.errorOccurred.connect(lambda _e, _t, item=w: registrar_erro("cartao " + item["nome"], f"{_e} | {_t}"))
                player.setSource(QUrl.fromLocalFile(w["caminho"]))
                if badge is not None:
                    player.durationChanged.connect(
                        lambda ms, item=w, b=badge: self._duracao_lida(item, b, ms))
                pilha.addWidget(video)
                pilha.setCurrentWidget(fundo)  # parado: mostra a foto; toca só no hover
                self._hover.registrar(caixa, player, pilha, fundo, video)
                self._previews.append(player)
            except Exception:
                pass
            caixa.setCursor(Qt.CursorShape.PointingHandCursor)
            caixa.mousePressEvent = lambda _e, item=w: self.aplicar_wallpaper(item)
            v.addWidget(caixa)
            black = self.estado["config"].get("tema", "black") == "black"
            if selecionado:
                sel = QLabel(T("On screen"))
                sel.setStyleSheet("color:#FF5A5A;font-weight:700;" if black
                                  else "color:#A49BE0;font-weight:700;")
                v.addWidget(sel)
            linha_nome = QHBoxLayout()
            nome = QLabel(w["nome"]); nome.setWordWrap(True)
            linha_nome.addWidget(nome, 1)
            b_ren = QPushButton("✎"); b_ren.setFixedSize(24, 24)
            b_ren.setToolTip("Renomear este vídeo")
            b_ren.clicked.connect(lambda _=False, item=w: self._renomear(item))
            linha_nome.addWidget(b_ren)
            v.addLayout(linha_nome)
            partes = []
            if not self.modo_grade and w.get("duracao_ms"):
                partes.append(fmt_duracao(w["duracao_ms"]))
            if w.get("etiquetas"):
                partes.append("🏷 " + " · ".join(w["etiquetas"]))
            tam = fmt_tamanho(w["caminho"])
            if tam:
                partes.append(tam)
            if partes:
                lbl_info = QLabel(" · ".join(partes))
                lbl_info.setObjectName("suave"); lbl_info.setWordWrap(True)
                v.addWidget(lbl_info)
            linha = QHBoxLayout()
            chk = QCheckBox(T("In playlist")); chk.setChecked(w["na_playlist"])
            chk.toggled.connect(lambda marcado, item=w: self._toggle_playlist(item, marcado))
            linha.addWidget(chk); linha.addStretch(1)
            b_tag = QPushButton("🏷"); b_tag.setFixedWidth(36)
            b_tag.setToolTip("Editar etiquetas deste vídeo")
            b_tag.clicked.connect(lambda _=False, item=w: self._editar_etiquetas(item))
            linha.addWidget(b_tag)
            fav = bool(w.get("favorito"))
            b_fav = QPushButton("★" if fav else "☆"); b_fav.setFixedWidth(36)
            b_fav.setToolTip("Marcar como favorito")
            b_fav.setStyleSheet("color:#F2C14E;font-size:17px;" if fav else "font-size:17px;")
            b_fav.clicked.connect(lambda _=False, item=w: self._alternar_favorito(item))
            linha.addWidget(b_fav)
            b_rem = QPushButton(T("Remove")); b_rem.setFixedWidth(74)
            b_rem.clicked.connect(lambda _=False, item=w: self._remover(item))
            linha.addWidget(b_rem)
            v.addLayout(linha)
            return f

        def _toggle_playlist(self, w, marcado):
            w["na_playlist"] = marcado; self._salvar()

        def _alternar_favorito(self, w):
            w["favorito"] = not w.get("favorito")
            self._salvar(); self._render_grade()

        def _editar_etiquetas(self, w):
            texto, ok = QInputDialog.getText(
                self, "Etiquetas — " + w["nome"],
                "Escreva as etiquetas separadas por vírgula\n(ex.: anime, carros, natureza):",
                text=", ".join(w.get("etiquetas") or []))
            if not ok:
                return
            tags = []
            for parte in texto.replace(";", ",").split(","):
                t = parte.strip().lower()
                if t and t not in tags:
                    tags.append(t)
            w["etiquetas"] = tags
            self._salvar(); self._render_grade()

        def _duracao_lida(self, w, badge, ms):
            if not ms or ms <= 0:
                return
            if w.get("duracao_ms") != ms:
                w["duracao_ms"] = ms
                self._salvar()
            try:
                badge.setText(fmt_duracao(ms)); badge.show(); badge.raise_()
            except Exception:
                pass

        def _renomear(self, w):
            novo, ok = QInputDialog.getText(
                self, "Renomear vídeo",
                "Novo nome deste vídeo (muda só na biblioteca;\n o arquivo no PC continua igual):",
                text=w["nome"])
            if ok and novo.strip():
                w["nome"] = novo.strip()
                self._salvar(); self._render_grade()

        def _remover(self, w):
            self.estado["wallpapers"] = [x for x in self.estado["wallpapers"] if x["id"] != w["id"]]
            if self.estado["atual_id"] == w["id"]:
                self.estado["atual_id"] = None
                self.player_desktop.pausar(True); self.player_desktop.hide()
            self._salvar(); self._render_grade()

        def _adicionar_zip(self):
            arquivos, _ = QFileDialog.getOpenFileNames(self, "Adicionar wallpapers (.zip, .mlw ou vídeos)",
                "", "Wallpapers e vídeos (*.zip *.mlw *.mp4 *.webm *.mkv *.avi *.mov)")
            total = 0
            for a in arquivos:
                total += importar_arquivo(self.estado, a)
            self._salvar(); self._render_grade()
            QMessageBox.information(self, APP_NOME, f"{total} vídeo(s) adicionado(s) à biblioteca.")
            self._avisar_protegidos()

        def _adicionar_pasta(self):
            pasta = QFileDialog.getExistingDirectory(self, "Escolher pasta com vídeos")
            if not pasta:
                return
            if pasta not in self.estado["pastas_fonte"]:
                self.estado["pastas_fonte"].append(pasta)
            total = escanear_pasta(self.estado, pasta)
            self._salvar(); self._render_grade()
            QMessageBox.information(self, APP_NOME, f"{total} vídeo(s) encontrado(s) na pasta.")
            self._avisar_protegidos()

        def _avisar_protegidos(self):
            if not PROTEGIDOS:
                return
            nomes = "\n".join(PROTEGIDOS[:6])
            PROTEGIDOS.clear()
            QMessageBox.warning(self, APP_NOME,
                "Alguns arquivos NÃO foram importados:\n\n" + nomes +
                "\n\nEsses arquivos são do site MyLiveWallpapers e são PROTEGIDOS "
                "(criptografados): só o aplicativo oficial deles consegue tocar. "
                "Nenhum outro programa abre — nem o VLC, nem o player do Windows.\n\n"
                "Neste programa você pode usar qualquer vídeo comum (.mp4, .webm, "
                ".mkv) ou pacotes .zip com vídeos dentro.")

        # ---------- página: música ----------
        # ------------------------------------------------------------ Biblioteca
        def _pagina_biblioteca(self):
            w = QWidget(); w.setObjectName("fundoTransparente")
            v = QVBoxLayout(w); v.setContentsMargins(22, 18, 22, 12)
            t = QLabel(T("Library")); t.setObjectName("titulo"); v.addWidget(t)
            painel = QFrame(); painel.setObjectName("cartao")
            pv = QVBoxLayout(painel); pv.setContentsMargins(12, 10, 12, 12)
            lbl = QLabel("⬇  " + T("Download by link")); lbl.setStyleSheet("font-weight:700;")
            pv.addWidget(lbl)
            linha = QHBoxLayout()
            self.txt_link = QLineEdit()
            self.txt_link.setPlaceholderText(T("Paste a Moewalls or Motionbgs link (or a direct video link)"))
            self.txt_link.returnPressed.connect(self._baixar_link)
            linha.addWidget(self.txt_link, 1)
            b = QPushButton(T("Download")); b.setObjectName("primario")
            b.clicked.connect(self._baixar_link)
            linha.addWidget(b)
            pv.addLayout(linha)
            v.addWidget(painel)
            self.linha_categorias = QHBoxLayout(); self.linha_categorias.setSpacing(6)
            v.addLayout(self.linha_categorias)
            self.lbl_biblio_status = QLabel(""); self.lbl_biblio_status.setObjectName("suave")
            v.addWidget(self.lbl_biblio_status)
            self.biblio_scroll = QScrollArea(); self.biblio_scroll.setWidgetResizable(True)
            self.biblio_scroll.setObjectName("fundoTransparente")
            self.biblio_area = QWidget(); self.biblio_area.setObjectName("fundoTransparente")
            self.biblio_grid = QGridLayout(self.biblio_area); self.biblio_grid.setSpacing(14)
            self.biblio_grid.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
            self.biblio_scroll.setWidget(self.biblio_area)
            v.addWidget(self.biblio_scroll, 1)
            return w

        def _carregar_catalogo(self):
            import threading, time, urllib.request
            self.lbl_biblio_status.setText("Carregando a biblioteca…")
            def alvo():
                try:
                    url = URL_CATALOGO + ("&" if "?" in URL_CATALOGO else "?") + "t=" + str(int(time.time()))
                    req = urllib.request.Request(url, headers={"User-Agent": "LiveWallStudio"})
                    with urllib.request.urlopen(req, timeout=30) as r:
                        dados = json.loads(r.read().decode("utf-8"))
                    self._sinais_biblio.catalogo.emit(dados)
                except Exception as e:
                    self._sinais_biblio.erro.emit(
                        "Não consegui carregar a biblioteca. Confira sua internet e abra a página de novo.\n(" + str(e) + ")")
            threading.Thread(target=alvo, daemon=True).start()

        def _catalogo_recebido(self, dados):
            self._catalogo = (dados or {}).get("itens") or []
            while self.linha_categorias.count():
                it = self.linha_categorias.takeAt(0)
                if it.widget():
                    it.widget().deleteLater()
            cats = ["Todos"] + sorted({i.get("categoria", "Outros") for i in self._catalogo})
            self._biblio_categoria = "Todos"
            for c in cats:
                b = QPushButton(T("All") if c == "Todos" else c)
                b.setCheckable(True); b.setChecked(c == "Todos")
                b.clicked.connect(lambda _=False, cat=c: self._biblio_filtrar(cat))
                self.linha_categorias.addWidget(b)
            self.linha_categorias.addStretch(1)
            self.lbl_biblio_status.setText(f"{len(self._catalogo)} wallpapers na biblioteca")
            self._render_biblio()
            import threading, urllib.request
            def fotos():
                pasta = os.path.join(DADOS, "catalogo_fotos"); os.makedirs(pasta, exist_ok=True)
                for item in self._catalogo:
                    destino = os.path.join(pasta, item["id"] + ".jpg")
                    if not os.path.exists(destino):
                        try:
                            req = urllib.request.Request(item["foto"], headers={"User-Agent": "LiveWallStudio"})
                            with urllib.request.urlopen(req, timeout=30) as r, open(destino, "wb") as f:
                                f.write(r.read())
                        except Exception:
                            continue
                    self._sinais_biblio.foto.emit(item["id"], destino)
            threading.Thread(target=fotos, daemon=True).start()

        def _biblio_filtrar(self, categoria):
            self._biblio_categoria = categoria
            alvo = T("All") if categoria == "Todos" else categoria
            for i in range(self.linha_categorias.count()):
                wd = self.linha_categorias.itemAt(i).widget()
                if isinstance(wd, QPushButton):
                    wd.setChecked(wd.text() == alvo)
            self._render_biblio()

        def _biblio_foto(self, item_id, caminho):
            lbl = self._biblio_fotos.get(item_id)
            if lbl is not None and os.path.exists(caminho):
                lbl.setText("")
                lbl.setPixmap(QPixmap(caminho).scaled(180, 96, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                                      Qt.TransformationMode.SmoothTransformation))

        def _biblio_erro(self, mensagem):
            self.lbl_biblio_status.setText(mensagem)

        def _render_biblio(self):
            while self.biblio_grid.count():
                it = self.biblio_grid.takeAt(0)
                if it.widget():
                    it.widget().deleteLater()
            self._biblio_fotos = {}
            itens = [i for i in (self._catalogo or [])
                     if self._biblio_categoria == "Todos" or i.get("categoria") == self._biblio_categoria]
            baixados = {w.get("catalogo_id") for w in self.estado["wallpapers"]}
            for idx, item in enumerate(itens):
                f = QFrame(); f.setObjectName("cartao"); f.setFixedWidth(196)
                v = QVBoxLayout(f); v.setContentsMargins(8, 8, 8, 8)
                foto = QLabel("▶  vídeo"); foto.setFixedHeight(96)
                foto.setAlignment(Qt.AlignmentFlag.AlignCenter)
                foto.setStyleSheet("background:#26262E;border-radius:8px;color:#9A97A5;")
                v.addWidget(foto)
                self._biblio_fotos[item["id"]] = foto
                pasta = os.path.join(DADOS, "catalogo_fotos", item["id"] + ".jpg")
                if os.path.exists(pasta):
                    self._biblio_foto(item["id"], pasta)
                nome = QLabel(item["nome"]); nome.setWordWrap(True); v.addWidget(nome)
                info = QLabel(f"{item.get('duracao', '')} · {fmt_bytes(item.get('tamanho', 0))} · {item.get('categoria', '')}")
                info.setObjectName("suave"); v.addWidget(info)
                if item["id"] in baixados:
                    b = QPushButton("✓ Na biblioteca"); b.setEnabled(False)
                else:
                    b = QPushButton("⬇  " + T("Download")); b.setObjectName("primario")
                    b.clicked.connect(lambda _=False, it2=item: self._baixar_item_catalogo(it2))
                v.addWidget(b)
                self.biblio_grid.addWidget(f, idx // 4, idx % 4)
            if itens:
                linhas = (len(itens) + 3) // 4
                for r in range(64):
                    self.biblio_grid.setRowStretch(r, 0)
                self.biblio_grid.setRowStretch(linhas, 1)
                self.biblio_grid.addItem(QSpacerItem(1, 1, QSizePolicy.Policy.Minimum,
                                                     QSizePolicy.Policy.Expanding), linhas, 0)

        def _baixar_com_progresso(self, url, destino, titulo, ao_ok):
            barra = QProgressDialog(titulo, None, 0, 100, self)
            barra.setWindowTitle(APP_NOME)
            barra.setMinimumDuration(0)
            barra.show()
            sinais = _SinaisUpdate(); self._sinais_vivos.append(sinais)
            sinais.progresso.connect(barra.setValue)
            def pronto(caminho):
                barra.close(); ao_ok(caminho)
            sinais.pronto.connect(pronto)
            def falhou(m):
                barra.close()
                QMessageBox.warning(self, APP_NOME, "Não consegui baixar.\n\n" + str(m))
            sinais.erro.connect(falhou)
            import threading
            def alvo():
                try:
                    baixar_arquivo(url, destino, progresso=lambda p: sinais.progresso.emit(p))
                    sinais.pronto.emit(destino)
                except Exception as e:
                    sinais.erro.emit(str(e))
            threading.Thread(target=alvo, daemon=True).start()

        def _importar_baixado(self, caminho, nome=None, catalogo_id=None, categoria=None):
            antes = {w["id"] for w in self.estado["wallpapers"]}
            n = importar_arquivo(self.estado, caminho)
            if not n:
                QMessageBox.warning(self, APP_NOME, "O arquivo baixado não é um vídeo válido.")
                return
            for w in self.estado["wallpapers"]:
                if w["id"] not in antes:
                    if nome:
                        w["nome"] = nome
                    if catalogo_id:
                        w["catalogo_id"] = catalogo_id
                    if categoria:
                        w["etiquetas"] = [categoria.lower()]
            self._salvar(); self._render_grade(); self._render_biblio()

        def _baixar_item_catalogo(self, item):
            pasta = os.path.join(DADOS, "catalogo_tmp"); os.makedirs(pasta, exist_ok=True)
            tmp = os.path.join(pasta, item["id"] + ".mp4")
            def ok(caminho):
                self._importar_baixado(caminho, nome=item["nome"], catalogo_id=item["id"],
                                       categoria=item.get("categoria"))
                QMessageBox.information(self, APP_NOME,
                    f"“{item['nome']}” já está nos seus Papéis de parede.")
            self._baixar_com_progresso(item["video"], tmp, "Baixando " + item["nome"] + "…", ok)

        def _baixar_link(self):
            url = self.txt_link.text().strip()
            if not url.startswith("http"):
                QMessageBox.information(self, APP_NOME, "Cole um link válido primeiro (começando com http).")
                return
            self.lbl_biblio_status.setText("Procurando o vídeo nesse link…")
            import threading, re, urllib.request
            def alvo():
                try:
                    if re.search(r"\.(mp4|webm|mkv|mov)(\?|#|$)", url, re.I):
                        self._sinais_biblio.link.emit(url, "")
                        return
                    req = urllib.request.Request(url, headers={"User-Agent":
                        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"})
                    with urllib.request.urlopen(req, timeout=30) as r:
                        tipo = r.headers.get_content_type() or ""
                        if tipo.startswith("video/"):
                            self._sinais_biblio.link.emit(url, "")
                            return
                        html = r.read().decode("utf-8", "ignore")
                    titulo = ""
                    m = re.search(r"<title[^>]*>(.*?)</title>", html, re.I | re.S)
                    if m:
                        titulo = re.sub(r"\s+", " ", m.group(1)).strip()
                        titulo = re.split(r"\s*[|–—]\s*|\s+-\s+", titulo)[0].strip()[:60]
                    links = [l.replace("&amp;", "&") for l in
                             re.findall(r"https?://[^\s\"'<>]+?\.mp4(?:\?[^\s\"'<>]*)?", html)]
                    if not links:
                        self._sinais_biblio.erro.emit(
                            "Não achei o vídeo nessa página. Abra a página do wallpaper no site, "
                            "clique no botão de download dela e cole aqui o link direto do arquivo.")
                        return
                    links.sort(key=lambda l: ("download" not in l.lower(), len(l)))
                    self._sinais_biblio.link.emit(links[0], titulo)
                except Exception as e:
                    self._sinais_biblio.erro.emit("Não consegui abrir esse link.\n(" + str(e) + ")")
            threading.Thread(target=alvo, daemon=True).start()

        def _link_resolvido(self, url_video, titulo):
            self.lbl_biblio_status.setText("Vídeo encontrado — baixando…")
            pasta = os.path.join(DADOS, "catalogo_tmp"); os.makedirs(pasta, exist_ok=True)
            base = os.path.basename(url_video.split("?")[0]) or "video.mp4"
            if "." not in base:
                base += ".mp4"
            tmp = os.path.join(pasta, base)
            def ok(caminho):
                self._importar_baixado(caminho, nome=titulo or None)
                self.txt_link.clear()
                self.lbl_biblio_status.setText("Pronto! O vídeo já está nos seus Papéis de parede.")
                QMessageBox.information(self, APP_NOME, "Vídeo baixado e adicionado aos seus Papéis de parede.")
            self._baixar_com_progresso(url_video, tmp, "Baixando vídeo do link…", ok)

        def _pagina_musica(self):
            w = QWidget(); v = QVBoxLayout(w); v.setContentsMargins(22, 18, 22, 12)
            t = QLabel(T("Music")); t.setObjectName("titulo"); v.addWidget(t)
            sub = QLabel("Suas músicas para tocar junto com o wallpaper (pasta de músicas do programa).")
            sub.setObjectName("suave"); v.addWidget(sub)
            b = QPushButton("⇩ Adicionar músicas (mp3)"); b.clicked.connect(self._adicionar_musicas)
            v.addWidget(b)
            self.lista_musicas = QVBoxLayout(); v.addLayout(self.lista_musicas); v.addStretch(1)
            return w

        def _musicas(self):
            pasta = os.path.join(DADOS, "musicas")
            return sorted(f for f in os.listdir(pasta) if os.path.splitext(f)[1].lower() in EXTS_MUSICA)

        def _render_musicas(self):
            while self.lista_musicas.count():
                item = self.lista_musicas.takeAt(0)
                if item.widget():
                    item.widget().deleteLater()
            for m in self._musicas():
                b = QPushButton("♪  " + m)
                b.clicked.connect(lambda _=False, nome=m: self.tocar_musica(nome))
                self.lista_musicas.addWidget(b)
            if not self._musicas():
                l = QLabel("Nenhuma música ainda — adicione arquivos .mp3.")
                l.setObjectName("suave"); self.lista_musicas.addWidget(l)

        def _adicionar_musicas(self):
            arquivos, _ = QFileDialog.getOpenFileNames(self, "Adicionar músicas", "", "Áudio (*.mp3 *.wav *.ogg *.m4a)")
            for a in arquivos:
                shutil.copy2(a, os.path.join(DADOS, "musicas", os.path.basename(a)))
            self._render_musicas()

        def tocar_musica(self, nome):
            self.estado["musica_atual"] = nome; self._salvar()
            self.player_musica.setSource(QUrl.fromLocalFile(os.path.join(DADOS, "musicas", nome)))
            self.audio_musica.setVolume(self.estado["volume"] / 100.0)
            self.player_musica.play()
            self.lbl_musica.setText(f"♪ {nome}")
            self.btn_musica.setIcon(self._ico_pausa)

        def _musica_fim(self, status):
            from PySide6.QtMultimedia import QMediaPlayer as _MP
            if status == _MP.MediaStatus.EndOfMedia:
                self.proxima_musica()

        def proxima_musica(self, passo=1):
            ms = self._musicas()
            if not ms:
                return
            atual = self.estado.get("musica_atual")
            idx = ms.index(atual) if atual in ms else -1
            self.tocar_musica(ms[(idx + passo) % len(ms)])

        # ---------- página: playlist ----------
        def _pagina_playlist(self):
            w = QWidget(); v = QVBoxLayout(w); v.setContentsMargins(22, 18, 22, 12)
            t = QLabel(T("Wallpaper Playlist")); t.setObjectName("titulo"); v.addWidget(t)
            sub = QLabel("Os vídeos marcados entram na rotação (botões ⏮ ⏭ da barra inferior).")
            sub.setObjectName("suave"); v.addWidget(sub)
            self.lista_playlist = QVBoxLayout(); v.addLayout(self.lista_playlist); v.addStretch(1)
            return w

        def _render_playlist(self):
            while self.lista_playlist.count():
                item = self.lista_playlist.takeAt(0)
                if item.widget():
                    item.widget().deleteLater()
            for w in self.estado["wallpapers"]:
                chk = QCheckBox(f"{w['nome']}  —  na playlist")
                chk.setChecked(w["na_playlist"])
                chk.toggled.connect(lambda marcado, item=w: self._toggle_playlist(item, marcado))
                self.lista_playlist.addWidget(chk)
            if not self.estado["wallpapers"]:
                l = QLabel("Biblioteca vazia."); l.setObjectName("suave")
                self.lista_playlist.addWidget(l)

        # ---------- página: screensaver ----------
        def _pagina_screensaver(self):
            w = QWidget(); v = QVBoxLayout(w); v.setContentsMargins(22, 18, 22, 12)
            t = QLabel(T("Screensaver")); t.setObjectName("titulo"); v.addWidget(t)
            texto = QLabel("Prévia do protetor de tela: mostra o wallpaper atual em tela cheia.\n"
                           "(Transformar em .scr oficial do Windows entra numa próxima versão.)")
            texto.setObjectName("suave"); texto.setWordWrap(True); v.addWidget(texto)
            b = QPushButton("▶ Ver prévia em tela cheia (Esc para sair)")
            b.clicked.connect(self._previa_screensaver)
            v.addWidget(b); v.addStretch(1)
            return w

        def _previa_screensaver(self):
            atual = self._atual()
            if not atual:
                QMessageBox.information(self, T("Screensaver"), "Aplique um wallpaper primeiro.")
                return
            from PySide6.QtWidgets import QWidget as _W
            if not hasattr(self, "_previa"):
                self._previa_player = QMediaPlayer(self)
                self._previa_video = QVideoWidget()
                self._previa_player.setVideoOutput(self._previa_video)
                self._previa_player.setLoops(QMediaPlayer.Loops.Infinite)
                self._previa_video.keyPressEvent = lambda e: self._previa_video.close()
            self._previa_player.setSource(QUrl.fromLocalFile(atual["caminho"]))
            self._previa_video.showFullScreen()
            self._previa_player.play()

        # ---------- página: mini player ----------
        def _pagina_miniplayer(self):
            w = QWidget(); v = QVBoxLayout(w); v.setContentsMargins(22, 18, 22, 12)
            t = QLabel(T("Mini MP3 Player")); t.setObjectName("titulo"); v.addWidget(t)
            sub = QLabel(T("Use the bottom bar: ▶ Play music, ⏮ ⏭ to change tracks and the volume control."))
            sub.setObjectName("suave"); sub.setWordWrap(True); v.addWidget(sub)
            b = QPushButton(T("Open the Music tab")); b.clicked.connect(lambda: self.ir_para("musica"))
            v.addWidget(b); v.addStretch(1)
            return w

        # ---------- página: configurações ----------
        def _pagina_config(self):
            w = QWidget(); v = QVBoxLayout(w); v.setContentsMargins(22, 18, 22, 12)
            t = QLabel(T("Settings")); t.setObjectName("titulo"); v.addWidget(t)
            cfg = self.estado["config"]
            self.chk_energia = QCheckBox(T("Energy Saver — pausar o wallpaper quando um jogo/app estiver em tela cheia"))
            self.chk_energia.setChecked(cfg["economia_energia"])
            v.addWidget(self.chk_energia)
            self.chk_iniciar = QCheckBox(T("Iniciar com o Windows"))
            self.chk_iniciar.setChecked(cfg["iniciar_com_windows"])
            v.addWidget(self.chk_iniciar)
            linha = QHBoxLayout()
            linha.addWidget(QLabel(T("Trocar o wallpaper da playlist a cada (min, 0 = desligado):")))
            self.spin_giro = QSpinBox(); self.spin_giro.setRange(0, 600)
            self.spin_giro.setValue(cfg["girar_playlist_min"])
            linha.addWidget(self.spin_giro); linha.addStretch(1)
            v.addLayout(linha)
            v.addWidget(QLabel("Tema do programa:"))
            self.cmb_tema = QComboBox()
            self.cmb_tema.addItems(["BLACK Ninja (preto e vermelho)", "Roxo clássico"])
            self.cmb_tema.setCurrentIndex(0 if cfg.get("tema", "black") == "black" else 1)
            self.cmb_tema.currentIndexChanged.connect(self._tema_mudou)
            v.addWidget(self.cmb_tema)
            self.chk_marca = QCheckBox("Mostrar o ninja grande no fundo (marca d'água)")
            self.chk_marca.setChecked(cfg.get("marca_dagua", True))
            self.chk_marca.toggled.connect(self._marca_mudou)
            v.addWidget(self.chk_marca)
            linha_m = QHBoxLayout()
            linha_m.addWidget(QLabel("Força da marca d'água:"))
            self.slider_marca = QSlider(Qt.Orientation.Horizontal)
            self.slider_marca.setRange(5, 60); self.slider_marca.setFixedWidth(160)
            self.slider_marca.setValue(int(cfg.get("marca_forca", 30)))
            self.slider_marca.valueChanged.connect(self._marca_forca_mudou)
            linha_m.addWidget(self.slider_marca); linha_m.addStretch(1)
            v.addLayout(linha_m)
            v.addWidget(QLabel("Idioma / Language:"))
            self.cmb_idioma = QComboBox()
            self.cmb_idioma.addItems(["Português", "English"])
            self.cmb_idioma.setCurrentIndex(0 if cfg.get("idioma", "pt") == "pt" else 1)
            self.cmb_idioma.currentIndexChanged.connect(self._idioma_mudou)
            v.addWidget(self.cmb_idioma)
            pastas = QLabel(T("Pastas de origem: ") + (", ".join(self.estado["pastas_fonte"]) or T("nenhuma")))
            pastas.setObjectName("suave"); pastas.setWordWrap(True); v.addWidget(pastas)
            b = QPushButton(T("Salvar configurações")); b.setObjectName("primario")
            b.clicked.connect(self._salvar_config)
            v.addWidget(b)
            lbl_v = QLabel(T("Versão instalada: ") + VERSAO); lbl_v.setObjectName("suave")
            v.addWidget(lbl_v)
            b_up = QPushButton(T("🔄 Verificar atualizações agora"))
            b_up.clicked.connect(self._verificar_manual)
            v.addWidget(b_up)
            v.addStretch(1)
            return w

        def _salvar_config(self):
            self.estado["config"]["economia_energia"] = self.chk_energia.isChecked()
            self.estado["config"]["iniciar_com_windows"] = self.chk_iniciar.isChecked()
            self.estado["config"]["girar_playlist_min"] = self.spin_giro.value()
            definir_iniciar_com_windows(self.chk_iniciar.isChecked())
            self._reconfig_timer(); self._salvar()
            QMessageBox.information(self, APP_NOME, T("Configurações salvas."))

        # ---------- barra inferior ----------
        def _montar_barra_inferior(self):
            # Barra NOVA (design aprovado pelo Killua): flutuante, cantos
            # arredondados, botoes redondos com icones DESENHADOS (sem os
            # emojis coloridos do Windows), pilula principal e volume em %.
            embrulho = QWidget(); embrulho.setObjectName("fundoTransparente")
            ev = QVBoxLayout(embrulho); ev.setContentsMargins(10, 6, 10, 10)
            barra = QFrame(); barra.setObjectName("barra")
            h = QHBoxLayout(barra); h.setContentsMargins(14, 10, 14, 10); h.setSpacing(10)
            ev.addWidget(barra)

            self._ico_play = _icone_desenhado("play")
            self._ico_pausa = _icone_desenhado("pausa")
            self._ico_ant = _icone_desenhado("anterior", cor="#E8E6EC")
            self._ico_prox = _icone_desenhado("proximo", cor="#E8E6EC")
            self._ico_ant_c = _icone_desenhado("anterior", cor="#9A97A5")
            self._ico_prox_c = _icone_desenhado("proximo", cor="#9A97A5")

            pausado = self.estado["pausado"]
            self.btn_pausar = QPushButton(
                T("Continuar papel de parede") if pausado else T("Pausar papel de parede"))
            self.btn_pausar.setObjectName("pilula")
            self.btn_pausar.setIcon(self._ico_play if pausado else self._ico_pausa)
            self.btn_pausar.clicked.connect(self._alternar_pausa)
            h.addWidget(self.btn_pausar)
            b_ant = QPushButton(); b_ant.setObjectName("redondo"); b_ant.setFixedSize(34, 34)
            b_ant.setIcon(self._ico_ant); b_ant.clicked.connect(lambda: self._passo_wallpaper(-1))
            b_prox = QPushButton(); b_prox.setObjectName("redondo"); b_prox.setFixedSize(34, 34)
            b_prox.setIcon(self._ico_prox); b_prox.clicked.connect(lambda: self._passo_wallpaper(1))
            h.addWidget(b_ant); h.addWidget(b_prox)

            div1 = QFrame(); div1.setObjectName("divisor"); div1.setFixedWidth(1)
            h.addWidget(div1)

            self.btn_musica = QPushButton(); self.btn_musica.setObjectName("redondoG")
            self.btn_musica.setFixedSize(38, 38); self.btn_musica.setIcon(self._ico_play)
            self.btn_musica.clicked.connect(self._alternar_musica)
            h.addWidget(self.btn_musica)
            b_ma = QPushButton(); b_ma.setObjectName("redondo"); b_ma.setFixedSize(30, 30)
            b_ma.setIcon(self._ico_ant_c); b_ma.clicked.connect(lambda: self.proxima_musica(-1))
            b_mp = QPushButton(); b_mp.setObjectName("redondo"); b_mp.setFixedSize(30, 30)
            b_mp.setIcon(self._ico_prox_c); b_mp.clicked.connect(lambda: self.proxima_musica(1))
            h.addWidget(b_ma); h.addWidget(b_mp)

            div2 = QFrame(); div2.setObjectName("divisor"); div2.setFixedWidth(1)
            h.addWidget(div2)

            meio = QVBoxLayout()
            atual = self._atual()
            self.lbl_atual = QLabel(f"🎬 {atual['nome']}  ·  Mesmo em todas as telas" if atual
                                    else T("Nenhum papel de parede aplicado"))
            self.lbl_musica = QLabel(f"♪ {self.estado['musica_atual']}" if self.estado.get("musica_atual")
                                     else "♪ No mp3 music set")
            self.lbl_musica.setObjectName("suave")
            meio.addWidget(self.lbl_atual); meio.addWidget(self.lbl_musica)
            h.addLayout(meio, 1)

            lbl_som = QLabel()
            lbl_som.setPixmap(_icone_desenhado("som", cor="#C9C7D1", tam=28).pixmap(28, 28))
            h.addWidget(lbl_som)
            self.slider_vol = QSlider(Qt.Orientation.Horizontal); self.slider_vol.setRange(0, 100)
            self.slider_vol.setValue(self.estado["volume"]); self.slider_vol.setFixedWidth(110)
            self.slider_vol.valueChanged.connect(self._volume)
            h.addWidget(self.slider_vol)
            self.lbl_vol = QLabel(f"{self.estado['volume']}%"); self.lbl_vol.setFixedWidth(38)
            h.addWidget(self.lbl_vol)
            return embrulho

        def _alternar_pausa(self):
            self.estado["pausado"] = not self.estado["pausado"]
            self.player_desktop.pausar(self.estado["pausado"])
            self.btn_pausar.setText(T("Continuar papel de parede") if self.estado["pausado"] else T("Pausar papel de parede"))
            self.btn_pausar.setIcon(self._ico_play if self.estado["pausado"] else self._ico_pausa)
            self._salvar()

        def _alternar_musica(self):
            from PySide6.QtMultimedia import QMediaPlayer as _MP
            if self.player_musica.playbackState() == _MP.PlaybackState.PlayingState:
                self.player_musica.pause(); self.btn_musica.setIcon(self._ico_play)
            else:
                if self.estado.get("musica_atual"):
                    self.tocar_musica(self.estado["musica_atual"])
                else:
                    ms = self._musicas()
                    if ms:
                        self.tocar_musica(ms[0])
                    else:
                        QMessageBox.information(self, "Music", "Adicione músicas na aba Music primeiro.")

        def _passo_wallpaper(self, passo):
            lista = [w for w in self.estado["wallpapers"] if w["na_playlist"]] or self.estado["wallpapers"]
            if not lista:
                return
            atual = self._atual()
            idx = lista.index(atual) if atual in lista else -1
            self.aplicar_wallpaper(lista[(idx + passo) % len(lista)])

        def _volume(self, valor):
            self.estado["volume"] = valor
            if hasattr(self, "lbl_vol"):
                self.lbl_vol.setText(f"{valor}%")
            self.player_desktop.audio.setVolume(valor / 100.0)
            self.audio_musica.setVolume(valor / 100.0)
            self._salvar()

    app = QApplication(sys.argv)
    app.setStyleSheet(gerar_estilo(estado["config"].get("tema", "black")))
    app.setApplicationName(APP_NOME)
    # Trava de cópia única: se o programa já estiver aberto (ex.: abriu com o
    # Windows e ficou na bandeja), clicar no atalho só traz a janela que já
    # existe — nunca abre uma segunda cópia (era o que duplicava o ícone).
    from PySide6.QtNetwork import QLocalServer, QLocalSocket
    _sock = QLocalSocket()
    _sock.connectToServer("LiveWallStudio-unico")
    if _sock.waitForConnected(400):
        _sock.write(b"quieto" if "--minimizado" in sys.argv else b"mostrar")
        _sock.flush(); _sock.waitForBytesWritten(400)
        _sock.disconnectFromServer()
        sys.exit(0)
    QLocalServer.removeServer("LiveWallStudio-unico")
    servidor_unico = QLocalServer()
    servidor_unico.listen("LiveWallStudio-unico")
    janela = Janela()
    def _outra_copia_chamou():
        conexao = servidor_unico.nextPendingConnection()
        if conexao is None:
            return
        conexao.waitForReadyRead(400)
        dados = bytes(conexao.readAll())
        conexao.disconnectFromServer()
        if b"mostrar" in dados:
            janela._mostrar_da_bandeja()
    servidor_unico.newConnection.connect(_outra_copia_chamou)
    if "--minimizado" not in sys.argv:
        janela.show()
    else:
        janela.showMinimized()
    sys.exit(app.exec())

def caminho_icone():
    """Acha o icone.png/.ico: na pasta do projeto, na pasta do .exe,
    na _internal do PyInstaller ou no _MEIPASS."""
    bases = [os.path.dirname(os.path.abspath(__file__)),
             os.path.dirname(os.path.abspath(sys.executable)),
             os.path.join(os.path.dirname(os.path.abspath(sys.executable)), "_internal"),
             getattr(sys, "_MEIPASS", "")]
    for b in bases:
        if not b:
            continue
        for nome in ("icone.png", "icone.ico"):
            p = os.path.join(b, nome)
            if os.path.exists(p):
                return p
    return None

def registrar_erro(contexto, detalhe):
    """Grava o erro REAL do player num arquivo (diagnóstico) — sem isso,
    qualquer correção é chute: o aviso na tela não diz o motivo de verdade."""
    try:
        with open(os.path.join(DADOS, "ultimo-erro.txt"), "a", encoding="utf-8") as f:
            f.write(f"[{contexto}] {detalhe}\n")
    except Exception:
        pass

if __name__ == "__main__":
    if "--teste-logica" in sys.argv:
        # teste sem interface: importação, persistência e estado
        e = carregar_estado()
        print("estado ok:", len(e["wallpapers"]), "wallpapers | config:", e["config"])
        print("workerw (só Windows):", "n/a" if sys.platform != "win32" else _achar_workerw())
    else:
        montar_interface()
