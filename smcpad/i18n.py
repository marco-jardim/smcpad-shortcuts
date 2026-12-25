"""Portuguese translations; English is the source language."""
import ctypes

PORTUGUESE = {
    "Volume": "Volume",
    "Microphone": "Microfone",
    "Brightness": "Brilho",
    "muted": "mudo",
    "on": "ligado",
    "no audio": "sem áudio",
    "Invalid settings": "Configuração inválida",
    "see log": "veja o log",
    "SMC-PAD mapping": "Mapeamento do SMC-PAD",
    "Pads, bank {}": "Pads, banco {}",
    "Knobs, bank {}": "Knobs, banco {}",
    "Knob {}": "Knob {}",
    "Pad {}": "Pad {}",
    "Buttons": "Botões",
    "Button {}": "Botão {}",
    "Back": "Voltar",
    "Forward": "Avançar",
    "Press a pad, turn a knob, or click one here":
        "Aperte um pad, gire um knob ou clique em um aqui",
    "Pause shortcuts while this window is open":
        "Pausar os atalhos enquanto esta janela estiver aberta",
    "Connected: press a pad to select it": "Conectado: aperte um pad para selecioná-lo",
    "Service not running: click a control to edit it":
        "Serviço parado: clique em um controle para editar",
    "Action": "Ação",
    "Nothing": "Nada",
    "Key combination": "Combinação de teclas",
    "Open app, file or site": "Abrir aplicativo, arquivo ou site",
    "Run command": "Executar comando",
    "Lock the PC": "Bloquear o PC",
    "Toggle microphone": "Ligar/desligar microfone",
    "Common shortcuts": "Atalhos comuns",
    "Browse...": "Procurar...",
    "Controls the volume of": "Controla o volume de",
    "Target: master, mic, active, brightness:1 or a process name. Empty: nothing.":
        "Alvo: master, mic, active, brightness:1 ou o nome do processo. Vazio: nada.",
    "Example: ctrl+shift+m": "Exemplo: ctrl+shift+m",
    "Example: C:\\Apps\\app.exe or https://example.com":
        "Exemplo: C:\\Apps\\app.exe ou https://example.com",
    "Example: shutdown.exe /s /t 60": "Exemplo: shutdown.exe /s /t 60",
    "Save": "Salvar",
    "Saved": "Salvo",
    "Could not save": "Não foi possível salvar",
    "Screenshot of an area": "Capturar uma área",
    "Full screenshot": "Capturar a tela inteira",
    "Record the screen": "Gravar a tela",
    "Clipboard history": "Histórico da área de transferência",
    "Show desktop": "Mostrar a área de trabalho",
    "Task view": "Visão de tarefas",
    "Task Manager": "Gerenciador de Tarefas",
    "Voice typing": "Digitação por voz",
    "Play/pause": "Play/pause",
    "Next track": "Próxima faixa",
    "Previous track": "Faixa anterior",
    "Mute sound": "Mudo geral",
    "Copy": "Copiar",
    "Paste": "Colar",
    "Undo": "Desfazer",
}
_portuguese = False


def set_language(language):
    global _portuguese
    if language == "auto":
        primary = ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF
        _portuguese = primary == 0x16
    else:
        _portuguese = language.lower().startswith("pt")


def tr(text):
    return PORTUGUESE.get(text, text) if _portuguese else text
