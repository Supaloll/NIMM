# -*- coding: utf-8 -*-
"""
Module STT — Speech-to-Text via Whisper local.
Architecture v2 : enregistrement côté client (MediaRecorder),
transcription côté serveur (Whisper).
Fonctionne sur mobile (Tailscale) et PC.

Deux moteurs, choisis au chargement :
  - faster-whisper (préféré) : les MÊMES modèles Whisper, servis par
    CTranslate2. Sur processeur, en int8 : nettement plus rapide et plus
    léger en mémoire que le Whisper d'origine. Il apporte aussi un filtre de
    voix (VAD) qui écarte les passages sans parole — bruits de fond, silences
    — avant la transcription.
  - openai-whisper (repli) : le Whisper d'origine, utilisé seulement si
    faster-whisper n'est pas installé ou refuse de se charger. Rien ne casse
    tant que `pip install faster-whisper` n'a pas été fait.

Le moteur tourne sur PROCESSEUR. Le 09/12/2026, torch.cuda.is_available()
répondait False chez Laurent : la carte graphique n'était pas utilisable
sans une installation CUDA à part.
"""
import tempfile
import os

# Pointer ffmpeg vers imageio-ffmpeg (pas besoin d'installation systeme).
# Sert au repli openai-whisper ; faster-whisper décode avec PyAV, sans ffmpeg.
try:
    import imageio_ffmpeg
    _ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
    _ffmpeg_dir = os.path.dirname(_ffmpeg_exe)
    os.environ['PATH'] = _ffmpeg_dir + os.pathsep + os.environ.get('PATH', '')

    # Creer un alias ffmpeg.exe si le binaire a un nom different
    _ffmpeg_alias = os.path.join(_ffmpeg_dir, 'ffmpeg.exe')
    if not os.path.exists(_ffmpeg_alias) and os.path.basename(_ffmpeg_exe) != 'ffmpeg.exe':
        import shutil
        shutil.copy2(_ffmpeg_exe, _ffmpeg_alias)
        print(f"[STT] Alias ffmpeg.exe cree -> {os.path.basename(_ffmpeg_exe)}")
except ImportError:
    pass


# Nom du modèle côté faster-whisper. « large » désigne la dernière version.
_NOMS_FASTER = {'tiny': 'tiny', 'base': 'base', 'small': 'small',
                'medium': 'medium', 'large': 'large-v3'}

# Nombre de transcriptions candidates comparées avant de choisir. 5 est la
# valeur courante ; 8 (l'ancien réglage) coûtait du temps pour un gain
# négligeable sur des phrases parlées courtes.
BEAM_SIZE = 5


class STTModule:
    MODEL_SIZE = "base"  # fallback si DB inaccessible

    def __init__(self, hub):
        self.hub         = hub
        self.module_name = "stt"
        self._model      = None
        self.moteur      = None   # 'faster-whisper' ou 'openai-whisper', une fois chargé
        # Lire le modele configure depuis la DB
        try:
            from core.database import get_setting
            configured = get_setting('stt_model', self.MODEL_SIZE)
            if configured in ('tiny', 'base', 'small', 'medium', 'large'):
                self.MODEL_SIZE = configured
        except Exception:
            pass  # fallback sur base

    def _get_model(self):
        if self._model is None:
            try:
                from faster_whisper import WhisperModel
                nom = _NOMS_FASTER.get(self.MODEL_SIZE, self.MODEL_SIZE)
                print(f"[STT] Chargement faster-whisper ({nom}, processeur, int8)...")
                self._model = WhisperModel(nom, device="cpu", compute_type="int8")
                self.moteur = 'faster-whisper'
            except Exception as e:
                # Pas installé, ou chargement refusé : le Whisper d'origine
                # prend le relais, comme avant.
                print(f"[STT] faster-whisper indisponible ({e}) -> Whisper d'origine.")
                import whisper
                print("[STT] Chargement Whisper...")
                self._model = whisper.load_model(self.MODEL_SIZE)
                self.moteur = 'openai-whisper'
            print(f"[STT] Whisper prêt ({self.moteur}, modèle {self.MODEL_SIZE}).")
        return self._model

    def transcribe_file(self, path: str, initial_prompt: str = None) -> dict:
        """
        Transcrit un fichier audio (webm, wav, mp3…) via Whisper.
        Appelé depuis main.py dans un run_in_executor pour ne pas bloquer l'event loop.
        """
        try:
            model = self._get_model()
            prompt = initial_prompt[:300] if initial_prompt else None
            if self.moteur == 'faster-whisper':
                segments, _info = model.transcribe(
                    path,
                    language="fr",
                    beam_size=BEAM_SIZE,
                    condition_on_previous_text=False,
                    no_speech_threshold=0.3,
                    initial_prompt=prompt,
                    # Filtre de voix : les passages sans parole (bruit de
                    # fond, silences) ne sont pas transcrits — moins
                    # d'inventions de Whisper sur du bruit, et plus rapide.
                    vad_filter=True,
                )
                # `segments` est un générateur : c'est en le parcourant que
                # la transcription se fait réellement.
                text = "".join(s.text for s in segments).strip()
            else:
                kwargs = dict(
                    language="fr",
                    fp16=False,
                    beam_size=BEAM_SIZE,
                    condition_on_previous_text=False,
                    no_speech_threshold=0.3,
                )
                if prompt:
                    kwargs["initial_prompt"] = prompt
                result = model.transcribe(path, **kwargs)
                text   = result["text"].strip()
            print(f"[STT] {text[:80]}")
            return {"status": "ok", "text": text}
        except Exception as e:
            print(f"[STT] Erreur transcription : {e}")
            return {"status": "erreur", "text": "", "error": str(e)}
