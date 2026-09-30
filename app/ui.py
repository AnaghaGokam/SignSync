import queue
import threading
import time
import tkinter as tk
from tkinter import messagebox, ttk
import webbrowser
import random

try:
    from PIL import Image, ImageTk
except Exception:
    Image = None
    ImageTk = None

from .config import APP_NAME, APP_VERSION, COLORS, UI_FONT, PHRASES_PATH, PROGRESS_PATH
from .progress import ProgressStore
from .learning import SignCatalog
from .gamification import ChallengeEngine
from .speech_to_sign import SpeechToSignEngine
from .microphone import MicrophoneRecognizer
from .two_person import ConversationSession
from .language_translation import LanguageTranslator, SUPPORTED_LANGUAGES

class AuroraUI:
    def __init__(self, root, translator=None, speech_engine=None):
        self.root = root
        self.translator = translator
        self.speech_engine = speech_engine
        self.progress = ProgressStore(PROGRESS_PATH)
        self.catalog = SignCatalog(PHRASES_PATH)
        self.challenge = ChallengeEngine(self.progress)
        self.speech_to_sign = SpeechToSignEngine(self.catalog.words)
        self.conversation = ConversationSession()
        self.language_translator = LanguageTranslator()
        self.microphone = MicrophoneRecognizer()
        self.two_target_language = "Hindi"
        self.s2s_result = None
        self.page = None
        self.running = False
        self.after_id = None
        self.cap_thread = None
        self.worker_stop = threading.Event()
        self.result_queue = queue.Queue(maxsize=2)
        self.worker_error = None
        # hit-test, so the registry can safely span page changes.
        self.emergency_active = False
        self.emergency_message = ""
        self.history = []
        self.last_result = {}
        self.photo = None
        self.challenge_timer_id = None
        self.challenge_next_id = None
        self.challenge_mode = None
        self.challenge_state = {}
        self.root.title(f"{APP_NAME}  •  {APP_VERSION}")
        self.root.configure(bg=COLORS["bg"])
        self.root.minsize(1180, 760)
        self.build_shell()
        self.show_dashboard()

    def build_shell(self):
        top = tk.Frame(self.root, bg=COLORS["panel"], height=76)
        top.pack(fill="x")
        tk.Label(top, text="SignSync", font=(UI_FONT, 24, "bold"), fg=COLORS["cyan"], bg=COLORS["panel"]).pack(side="left", padx=(28, 8), pady=18)
        tk.Label(top, text="COMMUNICATION ASSISTANT", font=(UI_FONT, 12, "bold"), fg=COLORS["text"], bg=COLORS["panel"]).pack(side="left", pady=20)
        self.status_chip = tk.Label(top, text="● READY", font=(UI_FONT, 10, "bold"), fg=COLORS["mint"], bg=COLORS["panel2"], padx=14, pady=7)
        self.status_chip.pack(side="right", padx=28)

        self.nav = tk.Frame(self.root, bg=COLORS["panel"], width=210)
        self.nav.pack(side="left", fill="y")
        self.content = tk.Frame(self.root, bg=COLORS["bg"])
        self.content.pack(side="left", fill="both", expand=True)

        buttons = [
            ("⌂", "Dashboard", self.show_dashboard),
            ("◉", "Sign → Speech", self.show_live),
            ("↔", "Two-Person", self.show_two_person),
            ("◌", "Speech → Sign", self.show_speech_to_sign),
            ("★", "Learn Signs", self.show_learn),
            ("⚡", "Challenges", self.show_challenges),
            ("!", "Emergency", self.show_emergency),
            ("⚙", "Settings", self.show_settings),
        ]
        for icon, label, command in buttons:
            btn = tk.Button(self.nav, text=f"{icon}   {label}", command=command, anchor="w", relief="flat", bd=0,
                      bg=COLORS["panel"], fg=COLORS["muted"], activebackground=COLORS["card"],
                      activeforeground=COLORS["text"], font=(UI_FONT, 11, "bold"), padx=22, pady=13, cursor="hand2")
            btn.pack(fill="x", padx=8, pady=3)

        tk.Frame(self.nav, bg=COLORS["border"], height=1).pack(fill="x", padx=18, pady=16)
        self.nav_footer = tk.Label(self.nav, text="XP 0  •  Level 1  •  Streak 0", justify="left", font=(UI_FONT, 9), fg=COLORS["muted"], bg=COLORS["panel"])
        self.nav_footer.pack(anchor="w", padx=24)

    def clear(self):
        try:
            self.microphone.cancel()
        except Exception:
            pass
        self.stop_live()
        self._cancel_challenge_timers()
        for child in self.content.winfo_children():
            child.destroy()

    def title_block(self, eyebrow, title, desc):
        frame = tk.Frame(self.content, bg=COLORS["bg"])
        frame.pack(fill="x", padx=34, pady=(26, 18))
        tk.Label(frame, text=eyebrow.upper(), font=(UI_FONT, 9, "bold"), fg=COLORS["cyan"], bg=COLORS["bg"]).pack(anchor="w")
        tk.Label(frame, text=title, font=(UI_FONT, 25, "bold"), fg=COLORS["text"], bg=COLORS["bg"]).pack(anchor="w", pady=(4, 2))
        tk.Label(frame, text=desc, font=(UI_FONT, 10), fg=COLORS["muted"], bg=COLORS["bg"]).pack(anchor="w")
        return frame

    def _scrollable_body(self):
        shell = tk.Frame(self.content, bg=COLORS["bg"])
        shell.pack(fill="both", expand=True, padx=24, pady=(0, 18))
        canvas = tk.Canvas(shell, bg=COLORS["bg"], highlightthickness=0, bd=0)
        scrollbar = ttk.Scrollbar(shell, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)

        body = tk.Frame(canvas, bg=COLORS["bg"])
        window_id = canvas.create_window((0, 0), window=body, anchor="nw")

        def on_body_configure(_event=None):
            canvas.configure(scrollregion=canvas.bbox("all"))

        def on_canvas_configure(event):
            canvas.itemconfigure(window_id, width=event.width)

        body.bind("<Configure>", on_body_configure)
        canvas.bind("<Configure>", on_canvas_configure)

        def wheel(event):
            delta = -1 if event.delta > 0 else 1
            canvas.yview_scroll(delta * 3, "units")
            return "break"

        canvas.bind("<MouseWheel>", wheel)
        body.bind("<MouseWheel>", wheel)
        return body

    def card(self, parent, title, value="", accent=None, width=None):
        box = tk.Frame(parent, bg=COLORS["card"], highlightthickness=1, highlightbackground=COLORS["border"], width=width or 0)
        box.pack_propagate(False if width else True)
        tk.Label(box, text=title.upper(), font=(UI_FONT, 8, "bold"), fg=COLORS["muted"], bg=COLORS["card"]).pack(anchor="w", padx=18, pady=(14, 4))
        tk.Label(box, text=value, font=(UI_FONT, 20, "bold"), fg=accent or COLORS["text"], bg=COLORS["card"]).pack(anchor="w", padx=18, pady=(0, 14))
        return box

    def _button(self, parent, text, command, accent=None):
        """Create a consistently styled action button used across all pages."""
        btn = tk.Button(
            parent,
            text=text,
            command=command,
            relief="flat",
            bd=0,
            bg=COLORS["card"],
            fg=accent or COLORS["text"],
            activebackground=COLORS["panel2"],
            activeforeground=accent or COLORS["text"],
            font=(UI_FONT, 10, "bold"),
            padx=14,
            pady=11,
            cursor="hand2",
            highlightthickness=1,
            highlightbackground=COLORS["border"],
        )
        return btn

    def _metric(self, parent, title, variable, accent=None):
        """Create a compact status card with a live StringVar value."""
        box = tk.Frame(
            parent,
            bg=COLORS["card"],
            highlightthickness=1,
            highlightbackground=COLORS["border"],
        )
        box.pack(fill="x", pady=4)
        tk.Label(
            box,
            text=title,
            font=(UI_FONT, 8, "bold"),
            fg=COLORS["muted"],
            bg=COLORS["card"],
        ).pack(anchor="w", padx=18, pady=(12, 4))
        tk.Label(
            box,
            textvariable=variable,
            font=(UI_FONT, 14, "bold"),
            fg=accent or COLORS["text"],
            bg=COLORS["card"],
            wraplength=310,
            justify="left",
        ).pack(anchor="w", padx=18, pady=(0, 12))
        return box

    def refresh_footer(self):
        d = self.progress.data
        self.nav_footer.config(text=f"XP {d['xp']}  •  Level {d['level']}  •  Streak {d['streak']}")

    def show_dashboard(self):
        self.clear(); self.page = "dashboard"; self.status_chip.config(text="● READY", fg=COLORS["mint"])
        self.title_block("Overview", "Communication, redesigned.", "A single workspace for recognition, learning, shared conversation and emergency support.")
        d = self.progress.data
        stats = tk.Frame(self.content, bg=COLORS["bg"]); stats.pack(fill="x", padx=34)
        for title, value, accent in [("XP", str(d["xp"]), COLORS["cyan"]), ("LEVEL", str(d["level"]), COLORS["violet"]), ("STREAK", str(d["streak"]), COLORS["gold"]), ("SIGNS LEARNED", str(len(d["signs_learned"])), COLORS["mint"])]:
            self.card(stats, title, value, accent).pack(side="left", fill="both", expand=True, padx=(0, 12))
        lower = tk.Frame(self.content, bg=COLORS["bg"]); lower.pack(fill="both", expand=True, padx=34, pady=24)
        self.card(lower, "Daily mission", f"{self.challenge.current_challenge()[0]}\n{self.challenge.current_challenge()[1]}", COLORS["pink"]).pack(side="left", fill="both", expand=True, padx=(0,12))
        self.card(lower, "Recognized vocabulary", " • ".join(self.progress.data["signs_learned"][-8:]) or "Start your first session", COLORS["cyan"]).pack(side="left", fill="both", expand=True)
        self.refresh_footer()

    def show_live(self):
        self.clear(); self.page = "live"
        self.title_block("Live Mode", "Sign → Speech", "Recognition runs in the background so the interface stays responsive while the camera is active.")

        body = tk.Frame(self.content, bg=COLORS["bg"])
        body.pack(fill="both", expand=True, padx=34, pady=(0, 24))

        self.video = tk.Label(
            body,
            bg="#050912",
            text="Camera preview\nStart camera to begin",
            fg=COLORS["muted"],
            font=(UI_FONT, 14),
            anchor="center",
        )
        self.video.pack(side="left", fill="both", expand=True, padx=(0, 18))

        # Fixed-width control rail: controls remain visible while the camera is running.
        side = tk.Frame(body, bg=COLORS["bg"], width=350)
        side.pack(side="right", fill="y")
        side.pack_propagate(False)

        controls = tk.Frame(side, bg=COLORS["bg"])
        controls.pack(fill="x", pady=(0, 8))
        self.start_btn = self._button(controls, "START CAMERA", self.start_live, COLORS["cyan"])
        self.stop_btn = self._button(controls, "STOP CAMERA", self.stop_live, COLORS["danger"])
        self.clear_btn = self._button(controls, "CLEAR WORDS", self.clear_sentence, COLORS["violet"])
        self.speak_btn = self._button(controls, "SPEAK SENTENCE", self.speak_sentence, COLORS["mint"])
        for button in (self.start_btn, self.stop_btn, self.clear_btn, self.speak_btn):
            button.pack(fill="x", pady=4)

        self.live_word = tk.StringVar(value="—")
        self.live_words = tk.StringVar(value="")
        self.live_sentence = tk.StringVar(value="")
        self.live_conf = tk.StringVar(value="Confidence: informational")
        self.live_emergency = tk.StringVar(value="")
        self._metric(side, "LIVE PREDICTION", self.live_word, COLORS["cyan"])
        self._metric(side, "RECOGNIZED WORDS", self.live_words, COLORS["text"])
        self._metric(side, "NATURAL SENTENCE", self.live_sentence, COLORS["mint"])
        tk.Label(side, textvariable=self.live_conf, font=(UI_FONT, 9), fg=COLORS["muted"], bg=COLORS["bg"]).pack(anchor="w", pady=(3, 6))
        tk.Label(side, textvariable=self.live_emergency, font=(UI_FONT, 11, "bold"), fg=COLORS["danger"], bg=COLORS["bg"], wraplength=330, justify="left").pack(anchor="w", pady=5)

        self._update_live_buttons(False)

    def _update_live_buttons(self, running):
        if not hasattr(self, "start_btn") or not self.start_btn.winfo_exists():
            return
        self.start_btn.config(state=("disabled" if running else "normal"))
        self.stop_btn.config(state=("normal" if running else "disabled"))
        self.clear_btn.config(state="normal")
        self.speak_btn.config(state="normal")

    def start_live(self):
        if self.translator is None or self.page != "live":
            return
        if self.running:
            return

        self.running = True
        self.worker_error = None
        self.emergency_active = False
        self.worker_stop.clear()
        self.status_chip.config(text="● LIVE", fg=COLORS["cyan"])
        self._update_live_buttons(True)

        # Drain stale camera results so a restarted session begins fresh.
        try:
            while True:
                self.result_queue.get_nowait()
        except queue.Empty:
            pass

        self.cap_thread = threading.Thread(target=self._camera_worker, daemon=True)
        self.cap_thread.start()
        self._schedule_live_poll()

    def _camera_worker(self):
        pipeline = self.translator.camera_pipeline
        try:
            starter = getattr(pipeline, "start", None)
            if callable(starter):
                starter()

            while not self.worker_stop.is_set():
                result = self.translator.process()
                if result is not None:
                    try:
                        self.result_queue.put_nowait(result)
                    except queue.Full:
                        # Keep the newest frame/result; the UI only needs the latest state.
                        try:
                            self.result_queue.get_nowait()
                        except queue.Empty:
                            pass
                        try:
                            self.result_queue.put_nowait(result)
                        except queue.Full:
                            pass
                time.sleep(0.015)
        except Exception as exc:
            self.worker_error = exc
            try:
                self.result_queue.put_nowait({"_worker_error": exc})
            except queue.Full:
                pass
        finally:
            stopper = getattr(pipeline, "stop", None)
            if callable(stopper):
                try:
                    stopper()
                except Exception:
                    pass

    def _schedule_live_poll(self):
        if not self.running or self.page != "live":
            return
        self.after_id = self.root.after(30, self.poll_live)

    def stop_live(self):
        self.running = False
        self.worker_stop.set()

        if self.after_id is not None:
            try:
                self.root.after_cancel(self.after_id)
            except Exception:
                pass
            self.after_id = None

        if self.translator is not None:
            stopper = getattr(self.translator.camera_pipeline, "stop", None)
            if callable(stopper):
                try:
                    stopper()
                except Exception:
                    pass

        if hasattr(self, "video") and self.video.winfo_exists():
            self.video.config(image="", text="Camera preview\nStart camera to begin")
        self.photo = None
        if self.page == "live":
            self.status_chip.config(text="● READY", fg=COLORS["mint"])
            self._update_live_buttons(False)

    def poll_live(self):
        if not self.running or self.page != "live":
            return

        latest = None
        try:
            while True:
                latest = self.result_queue.get_nowait()
        except queue.Empty:
            pass

        if latest is not None:
            error = latest.get("_worker_error") if isinstance(latest, dict) else None
            if error is not None:
                self.running = False
                self.worker_stop.set()
                self.status_chip.config(text="● ERROR", fg=COLORS["danger"])
                self.live_conf.set(f"Camera pipeline: {type(error).__name__}")
                self._update_live_buttons(False)
                self.after_id = None
                return

            try:
                self.last_result = latest
                # Display any model prediction at or above 40% confidence.
                # The camera pipeline may expose the current prediction as
                # `label` even when its own stable-event gate has not fired.
                label = latest.get("label")
                conf = latest.get("confidence")
                visible_word = None
                if label and isinstance(conf, (int, float)) and conf >= 0.40:
                    visible_word = str(label).upper()
                    self.live_word.set(visible_word)
                    # Add a prediction to the visible word history only when
                    # the displayed word changes, preventing frame-by-frame spam.
                    if not self.history or self.history[-1] != visible_word:
                        self.history.append(visible_word)
                        self.history = self.history[-12:]
                        self.progress.mark_sign(visible_word)
                    self.live_words.set("  →  ".join(self.history))

                # Keep the accepted event for sentence/TTS behavior.
                accepted = latest.get("accepted_word")
                sentence = latest.get("sentence")
                if sentence:
                    self.live_sentence.set(sentence)

                conf = latest.get("confidence")
                self.live_conf.set(f"Confidence: {conf:.0%}" if isinstance(conf, (int, float)) else "Confidence: informational")
                emergency = latest.get("emergency")
                if emergency or (isinstance(sentence, str) and sentence.upper().startswith("EMERGENCY")):
                    self.handle_detected_emergency(sentence or str(emergency))
                elif not self.emergency_active:
                    self.live_emergency.set("")

                frame = latest.get("frame")
                if frame is None:
                    frame = latest.get("display_frame")
                if frame is None:
                    frame = latest.get("annotated_frame")
                if frame is not None and Image is not None and ImageTk is not None and self.video.winfo_exists():
                    import cv2
                    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                    image = Image.fromarray(rgb)
                    w = max(240, self.video.winfo_width())
                    h = max(180, self.video.winfo_height())
                    image.thumbnail((w - 10, h - 10))
                    self.photo = ImageTk.PhotoImage(image=image)
                    self.video.config(image=self.photo, text="")
            except Exception as exc:
                self.live_conf.set(f"UI update: {type(exc).__name__}")

        self.refresh_footer()
        self._schedule_live_poll()

    def clear_sentence(self):
        self.history = []
        if self.translator:
            fn = getattr(self.translator, "reset_sentence", None)
            if callable(fn): fn()
        self.live_words.set("")
        self.live_sentence.set("")
        self.live_word.set("—")
        self.live_emergency.set("")

    def speak_sentence(self):
        text = self.live_sentence.get().strip() if hasattr(self, "live_sentence") else ""
        if not text and self.translator:
            try:
                text = getattr(self.translator, "last_sentence", "") or ""
                if not text:
                    text = getattr(self.translator.assembler, "raw_text", lambda: "")()
            except Exception:
                text = ""
        if not text:
            if hasattr(self, "live_emergency"):
                self.live_emergency.set("Nothing to speak yet.")
            return
        self._speak_text(text, "Sentence spoken")


    def _speak_text(self, text, status=None):
        text = str(text or "").strip()
        if not text:
            return False
        if not self.speech_engine:
            if status and hasattr(self, "live_emergency"):
                try:
                    self.live_emergency.set("Speech engine is unavailable.")
                except Exception:
                    pass
            if status and hasattr(self, "two_status"):
                try:
                    self.two_status.config(text="Speech engine is unavailable")
                except Exception:
                    pass
            return False
        try:
            ok = bool(self.speech_engine.speak(text))
        except Exception as exc:
            ok = False
            error_text = f"Speech error: {type(exc).__name__}"
        else:
            error_text = "Speech engine could not queue the message."
        if status:
            message = status if ok else error_text
            if hasattr(self, "live_emergency"):
                try:
                    self.live_emergency.set(message)
                except Exception:
                    pass
            if hasattr(self, "two_status"):
                try:
                    self.two_status.config(text=message)
                except Exception:
                    pass
        return ok

    def show_two_person(self):
        self.clear(); self.page = "two"
        self.title_block(
            "Live Conversation",
            "Two-Person Mode",
            "One shared board: the signing person uses the camera, while the speaking person types a message."
        )

        outer = tk.Frame(self.content, bg=COLORS["bg"])
        outer.pack(fill="both", expand=True, padx=34, pady=(0,24))

        top = tk.Frame(outer, bg=COLORS["card"], highlightthickness=1, highlightbackground=COLORS["border"])
        top.pack(fill="x", pady=(0,12))
        tk.Label(top, text="SHARED CONVERSATION", font=(UI_FONT, 10, "bold"), fg=COLORS["cyan"], bg=COLORS["card"]).pack(side="left", padx=18, pady=12)
        self.two_status = tk.Label(top, text="Ready", font=(UI_FONT, 9), fg=COLORS["muted"], bg=COLORS["card"])
        self.two_status.pack(side="left", padx=8)
        actions = tk.Frame(top, bg=COLORS["card"])
        actions.pack(side="right", padx=14, pady=8)
        self.two_start_btn = self._button(actions, "START SIGN CAMERA", self.start_two_camera, COLORS["cyan"])
        self.two_start_btn.pack(side="left", padx=4)
        self.two_stop_btn = self._button(actions, "STOP CAMERA", self.stop_two_camera, COLORS["danger"])
        self.two_stop_btn.pack(side="left", padx=4)
        self.two_clear_btn = self._button(actions, "CLEAR CHAT", self.clear_two_conversation, COLORS["violet"])
        self.two_clear_btn.pack(side="left", padx=4)

        split = tk.Frame(outer, bg=COLORS["bg"])
        split.pack(fill="both", expand=True)

        left = tk.Frame(split, bg=COLORS["card"], highlightthickness=1, highlightbackground=COLORS["border"])
        left.pack(side="left", fill="both", expand=True, padx=(0,8))
        tk.Label(left, text="SIGNING PERSON", font=(UI_FONT, 10, "bold"), fg=COLORS["cyan"], bg=COLORS["card"]).pack(anchor="w", padx=16, pady=(12,6))
        self.two_video = tk.Label(left, bg="#050912", fg=COLORS["muted"], text="Camera stopped\nPress START SIGN CAMERA", font=(UI_FONT, 12))
        self.two_video.pack(fill="both", expand=True, padx=14, pady=(0,10))
        self.two_live_word = tk.StringVar(value="Live sign: —")
        self.two_live_sentence = tk.StringVar(value="Sentence: —")
        tk.Label(left, textvariable=self.two_live_word, font=(UI_FONT, 10, "bold"), fg=COLORS["cyan"], bg=COLORS["card"]).pack(anchor="w", padx=16, pady=(0,3))
        tk.Label(left, textvariable=self.two_live_sentence, font=(UI_FONT, 10), fg=COLORS["mint"], bg=COLORS["card"], wraplength=480, justify="left").pack(anchor="w", padx=16, pady=(0,12))

        right = tk.Frame(split, bg=COLORS["card"], highlightthickness=1, highlightbackground=COLORS["border"])
        right.pack(side="right", fill="both", expand=True, padx=(8,0))
        tk.Label(right, text="SPEAKING PERSON", font=(UI_FONT, 10, "bold"), fg=COLORS["mint"], bg=COLORS["card"]).pack(anchor="w", padx=16, pady=(12,6))
        lang_row = tk.Frame(right, bg=COLORS["card"]); lang_row.pack(fill="x", padx=16, pady=(0,8))
        tk.Label(lang_row, text="TRANSLATE CONVERSATION TO", font=(UI_FONT, 8, "bold"), fg=COLORS["muted"], bg=COLORS["card"]).pack(side="left")
        self.two_lang_var = tk.StringVar(value=self.two_target_language)
        self.two_lang_combo = ttk.Combobox(lang_row, textvariable=self.two_lang_var, values=SUPPORTED_LANGUAGES, state="readonly", width=18)
        self.two_lang_combo.pack(side="right")
        self.two_lang_combo.bind("<<ComboboxSelected>>", lambda e: self.translate_existing_two_messages())
        self.two_lang_status = tk.Label(right, text="Translations appear below each message.", font=(UI_FONT, 8), fg=COLORS["muted"], bg=COLORS["card"], wraplength=500, justify="left")
        self.two_lang_status.pack(anchor="w", padx=16, pady=(0,8))
        self.two_entry = tk.Entry(right, bg=COLORS["panel"], fg=COLORS["text"], insertbackground=COLORS["text"], relief="flat", font=(UI_FONT, 11))
        self.two_entry.pack(fill="x", padx=16, pady=(0,8))
        row = tk.Frame(right, bg=COLORS["card"]); row.pack(fill="x", padx=16, pady=(0,10))
        self._button(row, "SEND MESSAGE", self.send_two_speech, COLORS["mint"]).pack(side="left", fill="x", expand=True, padx=(0,4))
        self._button(row, "SPEAK OUT LOUD", self.speak_two_entry, COLORS["cyan"]).pack(side="right", fill="x", expand=True, padx=(4,0))

        tk.Label(right, text="SHARED TRANSCRIPT", font=(UI_FONT, 9, "bold"), fg=COLORS["muted"], bg=COLORS["card"]).pack(anchor="w", padx=16, pady=(6,6))
        self.two_transcript = tk.Text(
            right, height=14, bg=COLORS["panel"], fg=COLORS["text"], insertbackground=COLORS["text"],
            relief="flat", bd=0, wrap="word", font=(UI_FONT, 10), padx=14, pady=12, state="disabled"
        )
        self.two_transcript.pack(fill="both", expand=True, padx=16, pady=(0,16))

        self._set_two_buttons(False)
        self.render_two_transcript()

    def _set_two_buttons(self, running):
        if hasattr(self, "two_start_btn") and self.two_start_btn.winfo_exists():
            self.two_start_btn.config(state="disabled" if running else "normal")
            self.two_stop_btn.config(state="normal" if running else "disabled")
            self.two_clear_btn.config(state="normal")

    def start_two_camera(self):
        if self.translator is None or self.page != "two" or self.running:
            return
        self.running = True
        self.worker_stop.clear()
        self.worker_error = None
        self.emergency_active = False
        self.status_chip.config(text="● TWO-PERSON LIVE", fg=COLORS["cyan"])
        self.two_status.config(text="Sign camera running")
        self._set_two_buttons(True)
        try:
            while True:
                self.result_queue.get_nowait()
        except queue.Empty:
            pass
        self.cap_thread = threading.Thread(target=self._camera_worker, daemon=True)
        self.cap_thread.start()
        self._schedule_two_poll()

    def _schedule_two_poll(self):
        if not self.running or self.page != "two":
            return
        self.after_id = self.root.after(40, self.poll_two_camera)

    def stop_two_camera(self):
        if self.page != "two":
            self.stop_live()
            return
        self.running = False
        self.worker_stop.set()
        if self.after_id is not None:
            try:
                self.root.after_cancel(self.after_id)
            except Exception:
                pass
            self.after_id = None
        if self.translator is not None:
            stopper = getattr(self.translator.camera_pipeline, "stop", None)
            if callable(stopper):
                try:
                    stopper()
                except Exception:
                    pass
        if hasattr(self, "two_video") and self.two_video.winfo_exists():
            self.two_video.config(image="", text="Camera stopped\nPress START SIGN CAMERA")
        self.photo = None
        self.status_chip.config(text="● READY", fg=COLORS["mint"])
        if hasattr(self, "two_status") and self.two_status.winfo_exists():
            self.two_status.config(text="Camera stopped")
        self._set_two_buttons(False)

    def poll_two_camera(self):
        if not self.running or self.page != "two":
            return
        latest = None
        try:
            while True:
                latest = self.result_queue.get_nowait()
        except queue.Empty:
            pass
        if latest is not None:
            error = latest.get("_worker_error") if isinstance(latest, dict) else None
            if error is not None:
                self.stop_two_camera()
                self.two_status.config(text=f"Camera error: {type(error).__name__}")
                return
            self.last_result = latest
            label = latest.get("label")
            conf = latest.get("confidence")
            accepted = latest.get("accepted_word")
            sentence = latest.get("sentence")
            if label and isinstance(conf, (int, float)) and conf >= 0.40:
                word = str(label).upper()
                self.two_live_word.set(f"Live sign: {word}  •  {conf:.0%}")
            if sentence:
                self.two_live_sentence.set(f"Sentence: {sentence}")
            emergency = latest.get("emergency")
            if emergency or (isinstance(sentence, str) and sentence.upper().startswith("EMERGENCY")):
                self.handle_detected_emergency(sentence or str(emergency))

            # Add only newly accepted sign/sentence events.
            event_key = None
            event_text = None
            if sentence:
                event_key = ("sentence", str(sentence))
                event_text = str(sentence)
            elif accepted:
                event_key = ("word", str(accepted).upper())
                event_text = str(accepted).upper()
            last_key = getattr(self, "two_last_event_key", None)
            if event_key and event_key != last_key:
                self.two_last_event_key = event_key
                msg = self.conversation.add("Sign User", event_text, "sign")
                self.two_status.config(text=f"Sign message added • {event_text}")
                self.render_two_transcript()
                if msg:
                    self._translate_two_message(msg)

            frame = latest.get("frame")
            if frame is None:
                frame = latest.get("display_frame")
            if frame is None:
                frame = latest.get("annotated_frame")
            if frame is not None and Image is not None and ImageTk is not None and self.two_video.winfo_exists():
                import cv2
                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                image = Image.fromarray(rgb)
                w = max(300, self.two_video.winfo_width())
                h = max(220, self.two_video.winfo_height())
                image.thumbnail((w - 10, h - 10))
                self.photo = ImageTk.PhotoImage(image=image)
                self.two_video.config(image=self.photo, text="")
        self.refresh_footer()
        self._schedule_two_poll()

    def clear_two_conversation(self):
        self.conversation.clear()
        self.two_last_event_key = None
        if hasattr(self, "two_status") and self.two_status.winfo_exists():
            self.two_status.config(text="Conversation cleared")
        self.render_two_transcript()

    def render_two_transcript(self):
        if not hasattr(self, "two_transcript") or not self.two_transcript.winfo_exists():
            return
        self.two_transcript.config(state="normal")
        self.two_transcript.delete("1.0", "end")
        if not self.conversation.messages:
            self.two_transcript.insert("end", "No messages yet. Start the sign camera or send a speaking-person message.")
        else:
            for m in self.conversation.messages:
                prefix = "SIGN" if m.speaker == "Sign User" else "SPEECH"
                self.two_transcript.insert("end", f"{m.created_at}  •  {prefix}\n{m.text}\n")
                if getattr(m, "translation", ""):
                    lang = getattr(m, "translation_language", self.two_target_language)
                    self.two_transcript.insert("end", f"↳ {lang}: {m.translation}\n")
                self.two_transcript.insert("end", "\n")
        self.two_transcript.config(state="disabled")
        self.two_transcript.see("end")

    def _translate_two_message(self, message):
        if not hasattr(self, "two_lang_var"):
            return
        language = self.two_lang_var.get().strip() or "Hindi"
        self.two_target_language = language
        if hasattr(self, "two_lang_status") and self.two_lang_status.winfo_exists():
            self.two_lang_status.config(text=f"Translating to {language}…")

        def worker():
            try:
                translated = self.language_translator.translate(message.text, language)
                self.root.after(0, lambda: self._apply_two_translation(message, language, translated))
            except Exception as exc:
                self.root.after(0, lambda name=type(exc).__name__: self.two_lang_status.config(text=f"Translation unavailable ({name}). Install deep-translator and check internet access."))

        threading.Thread(target=worker, daemon=True).start()

    def _apply_two_translation(self, message, language, translated):
        message.translation = translated or ""
        message.translation_language = language
        if hasattr(self, "two_lang_status") and self.two_lang_status.winfo_exists():
            self.two_lang_status.config(text=f"Translated to {language}")
        self.render_two_transcript()

    def translate_existing_two_messages(self):
        if not hasattr(self, "two_lang_var"):
            return
        self.two_target_language = self.two_lang_var.get() or "Hindi"
        for message in list(self.conversation.messages):
            self._translate_two_message(message)

    def send_two_speech(self):
        if self.page != "two":
            return
        text = self.two_entry.get().strip()
        if not text:
            return
        msg = self.conversation.add("Speaking User", text, "speech")
        self.two_entry.delete(0, "end")
        self._speak_text(text, "Speaking-person message added")
        self.render_two_transcript()
        if msg:
            self._translate_two_message(msg)

    def speak_two_entry(self):
        if self.page != "two":
            return
        text = self.two_entry.get().strip()
        if text and self.speech_engine:
            self.speech_engine.speak(text)
            self.two_status.config(text="Speaking message aloud")

    def show_speech_to_sign(self):
        self.clear(); self.page = "speech"
        self.title_block("Reference", "Speech → Sign", "Enter or dictate English. The assistant maps words to your trained ISL vocabulary and opens real learning references.")

        panel = tk.Frame(self.content, bg=COLORS["card"], highlightthickness=1, highlightbackground=COLORS["border"])
        panel.pack(fill="x", padx=34, pady=(0,14))
        tk.Label(panel, text="PHRASE", font=(UI_FONT, 9, "bold"), fg=COLORS["muted"], bg=COLORS["card"]).pack(anchor="w", padx=18, pady=(14,6))
        row = tk.Frame(panel, bg=COLORS["card"]); row.pack(fill="x", padx=18, pady=(0,14))
        self.s2s_entry = tk.Entry(row, bg=COLORS["panel"], fg=COLORS["text"], insertbackground=COLORS["text"], relief="flat", font=(UI_FONT, 13))
        self.s2s_entry.pack(side="left", fill="x", expand=True, padx=(0,8))
        self.s2s_entry.insert(0, "I need water")
        self._button(row, "TRANSLATE", self.translate_speech_to_sign, COLORS["cyan"]).pack(side="left", padx=4)
        self.s2s_mic_btn = self._button(row, "🎙 MIC", self.capture_microphone_phrase, COLORS["mint"])
        self.s2s_mic_btn.pack(side="left", padx=4)

        self.s2s_info = tk.StringVar(value="Your trained vocabulary: words are mapped where available.")
        tk.Label(self.content, textvariable=self.s2s_info, font=(UI_FONT, 10), fg=COLORS["muted"], bg=COLORS["bg"]).pack(anchor="w", padx=34, pady=(0,8))

        wrap = tk.Frame(self.content, bg=COLORS["bg"])
        wrap.pack(fill="both", expand=True, padx=34, pady=(0,24))
        canvas = tk.Canvas(wrap, bg=COLORS["bg"], highlightthickness=0)
        scroll = tk.Scrollbar(wrap, command=canvas.yview)
        inner = tk.Frame(canvas, bg=COLORS["bg"])
        inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0,0), window=inner, anchor="nw")
        canvas.configure(yscrollcommand=scroll.set)
        canvas.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        self.s2s_cards = inner
        self.translate_speech_to_sign()

    def translate_speech_to_sign(self):
        text = self.s2s_entry.get().strip() if hasattr(self, "s2s_entry") else ""
        result = self.speech_to_sign.translate(text)
        self.s2s_result = result
        if result["matched"]:
            summary = "Mapped to trained signs: " + "  •  ".join(result["matched"])
        else:
            summary = "No trained-vocabulary words detected in this phrase yet."
        if result["unmatched"]:
            summary += "   Unmatched: " + ", ".join(result["unmatched"])
        self.s2s_info.set(summary)
        for child in self.s2s_cards.winfo_children():
            child.destroy()
        matched = result["matched"]
        if not matched:
            tk.Label(self.s2s_cards, text="Try a phrase using words such as I, NEED, WATER, HELP, DOCTOR, WHERE, BANK, BUS, TRAIN…", font=(UI_FONT, 12), fg=COLORS["muted"], bg=COLORS["bg"], justify="left").pack(anchor="w", pady=20)
            return
        for idx, word in enumerate(matched):
            box = tk.Frame(self.s2s_cards, bg=COLORS["card"], highlightthickness=1, highlightbackground=COLORS["border"])
            box.grid(row=idx//3, column=idx%3, sticky="nsew", padx=6, pady=6)
            tk.Label(box, text=word, font=(UI_FONT, 17, "bold"), fg=COLORS["cyan"], bg=COLORS["card"]).pack(anchor="w", padx=16, pady=(14,4))
            tk.Label(box, text="Trained ISL vocabulary", font=(UI_FONT, 9), fg=COLORS["muted"], bg=COLORS["card"]).pack(anchor="w", padx=16, pady=(0,10))
            self._button(box, "LEARN THIS SIGN", lambda w=word: webbrowser.open(self.speech_to_sign.youtube_url(w)), COLORS["mint"]).pack(fill="x", padx=14, pady=(0,14))
        for i in range(3):
            self.s2s_cards.grid_columnconfigure(i, weight=1)

    def capture_microphone_phrase(self):
        """Capture one English phrase without blocking the Tkinter UI."""
        if self.page != "speech" or not hasattr(self, "s2s_info"):
            return
        if getattr(self.microphone, "listening", False):
            return

        if hasattr(self, "s2s_mic_btn") and self.s2s_mic_btn.winfo_exists():
            self.s2s_mic_btn.config(state="disabled", text="🎙 LISTENING…")
        self.s2s_info.set("Opening microphone…")

        def status(text):
            self.root.after(0, lambda msg=text: self._set_s2s_status(msg))

        def done(text):
            self.root.after(0, lambda value=text: self._apply_microphone_phrase(value))

        def error(exc):
            self.root.after(0, lambda err=exc: self._microphone_failed(err))

        self.microphone.listen_async(status, done, error)

    def _set_s2s_status(self, text):
        if hasattr(self, "s2s_info"):
            try:
                self.s2s_info.set(str(text))
            except Exception:
                pass

    def _microphone_failed(self, exc):
        if hasattr(self, "s2s_mic_btn") and self.s2s_mic_btn.winfo_exists():
            self.s2s_mic_btn.config(state="normal", text="🎙 MIC")
        self.s2s_info.set(f"Microphone: {exc}")

    def _apply_microphone_phrase(self, text):
        if hasattr(self, "s2s_entry") and self.s2s_entry.winfo_exists():
            self.s2s_entry.delete(0, "end")
            self.s2s_entry.insert(0, text)
            self.translate_speech_to_sign()
        if hasattr(self, "s2s_mic_btn") and self.s2s_mic_btn.winfo_exists():
            self.s2s_mic_btn.config(state="normal", text="🎙 MIC")

    def show_learn(self):
        self.clear(); self.page = "learn"
        self.title_block("Learning Lab", "Learn Signs", "Practice your trained vocabulary, track what you have learned, and open ISL references for each word.")

        top = tk.Frame(self.content, bg=COLORS["bg"])
        top.pack(fill="x", padx=34, pady=(0, 12))
        d = self.progress.data
        learned = len(d.get("signs_learned", []))
        total = len(self.catalog.words)
        self.card(top, "Progress", f"{learned} / {total}", COLORS["mint"]).pack(side="left", fill="both", expand=True, padx=(0, 10))
        self.card(top, "XP", str(d.get("xp", 0)), COLORS["cyan"]).pack(side="left", fill="both", expand=True, padx=(0, 10))
        self.card(top, "Badges", str(len(d.get("badges", []))), COLORS["gold"]).pack(side="left", fill="both", expand=True)

        wrap = tk.Frame(self.content, bg=COLORS["bg"]); wrap.pack(fill="both", expand=True, padx=34, pady=(0,24))
        canvas = tk.Canvas(wrap, bg=COLORS["bg"], highlightthickness=0)
        scroll = tk.Scrollbar(wrap, command=canvas.yview)
        inner = tk.Frame(canvas, bg=COLORS["bg"])
        inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0,0), window=inner, anchor="nw")
        canvas.configure(yscrollcommand=scroll.set)
        canvas.pack(side="left", fill="both", expand=True); scroll.pack(side="right", fill="y")

        learned_set = set(d.get("signs_learned", []))
        for idx, word in enumerate(self.catalog.words):
            done = word in learned_set
            box = tk.Frame(inner, bg=COLORS["card"], highlightthickness=1, highlightbackground=COLORS["border"])
            box.grid(row=idx//3, column=idx%3, sticky="nsew", padx=6, pady=6)
            tk.Label(box, text=("✓  " if done else "○  ") + word,
                     font=(UI_FONT, 14, "bold"), fg=COLORS["mint"] if done else COLORS["text"], bg=COLORS["card"]).pack(anchor="w", padx=14, pady=(12,4))
            tk.Label(box, text="Trained ISL vocabulary", font=(UI_FONT, 9), fg=COLORS["muted"], bg=COLORS["card"]).pack(anchor="w", padx=14, pady=(0,8))
            actions = tk.Frame(box, bg=COLORS["card"]); actions.pack(fill="x", padx=12, pady=(0,12))
            self._button(actions, "LEARN / SEARCH", lambda w=word: self.open_sign_reference(w), COLORS["cyan"]).pack(side="left", fill="x", expand=True, padx=(0,5))
            self._button(actions, "MARK LEARNED", lambda w=word: self.mark_word_learned(w), COLORS["mint"]).pack(side="left", fill="x", expand=True, padx=(5,0))
        for i in range(3): inner.grid_columnconfigure(i, weight=1)

    def open_sign_reference(self, word):
        self.progress.mark_sign(word)
        webbrowser.open(self.catalog.youtube_search(word))
        self.show_learn()

    def mark_word_learned(self, word):
        self.progress.mark_sign(word)
        self.progress.add_xp(5)
        self.refresh_footer()
        self.show_learn()

    # ------------------------------------------------------------------
    # CHALLENGES / ARCADE
    # ------------------------------------------------------------------
    def _cancel_challenge_timers(self):
        for _attr in ("challenge_timer_id", "challenge_next_id"):
            _id = getattr(self, _attr, None)
            if _id is not None:
                try:
                    self.root.after_cancel(_id)
                except Exception:
                    pass
            setattr(self, _attr, None)
        self.challenge_mode = None
        self.challenge_state = {}

    def _challenge_stats(self):
        d = self.progress.data
        stats = d.setdefault("challenge_stats", {
            "games_played": 0,
            "best_flash_score": 0,
            "best_flash_combo": 0,
            "best_reflex_score": 0,
            "sentence_builder_wins": 0,
            "arcade_xp": 0,
            "sign_target_wins": 0,
            "sign_target_best_score": 0,
            "scenario_wins": 0,
        })
        return stats

    def _award_arcade_xp(self, amount):
        amount = max(0, int(amount))
        if amount:
            self.progress.add_xp(amount)
            stats = self._challenge_stats()
            stats["arcade_xp"] = int(stats.get("arcade_xp", 0)) + amount
            self.progress.save()
        self.refresh_footer()

    def _challenge_level_progress(self):
        xp = int(self.progress.data.get("xp", 0))
        level = max(1, xp // 100 + 1)
        into = xp % 100
        return level, into, 100

    def show_challenges(self):
        self.clear(); self.page = "challenge"
        self.status_chip.config(text="● ARCADE READY", fg=COLORS["violet"])
        self.title_block(
            "Gamified Learning",
            "Challenge Arena",
            "Short, repeatable games that build vocabulary, sentence order, speed and confidence."
        )

        body = self._scrollable_body()
        d = self.progress.data
        stats = self._challenge_stats()

        stats_bar = tk.Frame(body, bg=COLORS["bg"])
        stats_bar.pack(fill="x", pady=(0, 10))
        stat_items = [
            ("XP", str(d.get("xp", 0)), COLORS["cyan"]),
            ("LEVEL", str(d.get("level", 1)), COLORS["violet"]),
            ("STREAK", str(d.get("streak", 0)), COLORS["gold"]),
            ("QUIZ ACC", self.progress.quiz_accuracy_text(), COLORS["mint"]),
            ("ARCADE WINS", str(stats.get("sentence_builder_wins", 0)), COLORS["pink"]),
        ]
        for i, (title, value, accent) in enumerate(stat_items):
            self.card(stats_bar, title, value, accent).pack(side="left", fill="both", expand=True, padx=(0, 6 if i < len(stat_items)-1 else 0))

        level, into, total = self._challenge_level_progress()
        level_box = tk.Frame(body, bg=COLORS["panel2"], highlightthickness=1, highlightbackground=COLORS["border"])
        level_box.pack(fill="x", pady=(0, 10))
        tk.Label(level_box, text=f"LEVEL {level}", font=(UI_FONT, 10, "bold"), fg=COLORS["violet"], bg=COLORS["panel2"]).pack(side="left", padx=16, pady=9)
        tk.Label(level_box, text=f"{into} / {total} XP to next level", font=(UI_FONT, 9), fg=COLORS["muted"], bg=COLORS["panel2"]).pack(side="left")
        bar = ttk.Progressbar(level_box, mode="determinate", maximum=total, value=into, length=220)
        bar.pack(side="right", padx=16, pady=8)

        section = tk.Frame(body, bg=COLORS["bg"])
        section.pack(fill="x", pady=(0, 6))
        tk.Label(section, text="ARCADE MODES", font=(UI_FONT, 10, "bold"), fg=COLORS["cyan"], bg=COLORS["bg"]).pack(anchor="w")
        tk.Label(section, text="These two games are kept in the first row and have fixed-height cards so their controls and descriptions never get clipped.", font=(UI_FONT, 9), fg=COLORS["muted"], bg=COLORS["bg"]).pack(anchor="w", pady=(2, 7))

        arcade = tk.Frame(body, bg=COLORS["bg"])
        arcade.pack(fill="x", pady=(0, 12))
        modes = [
            ("FLASH SPRINT", "30-second missing-word race", "Answer fast, build a combo and beat your personal best.", self.start_flash_sprint, COLORS["cyan"]),
            ("SENTENCE BUILDER", "Build ISL sign order", "Arrange the sign words to match the natural sentence shown.", self.start_sentence_builder, COLORS["mint"]),
            ("VOCAB REFLEX", "Fast target-tap challenge", "Hit the target word before the timer runs out.", self.start_reflex_game, COLORS["violet"]),
            ("SIGN TARGET", "Real sign recognition", "Perform the target sign using your real camera and the 51-class model.", self.start_challenge_camera, COLORS["pink"]),
            ("SCENARIO MISSION", "Context-based sign sequence", "Complete a short Hospital, Travel, Help, Food or Water scenario with real signs.", self.start_scenario_mission, COLORS["gold"]),
        ]
        for i, (title, subtitle, body_text, command, accent) in enumerate(modes):
            box = tk.Frame(arcade, bg=COLORS["card"], highlightthickness=1, highlightbackground=COLORS["border"], height=148)
            box.grid(row=i//2, column=i%2, sticky="nsew", padx=4, pady=4)
            box.grid_propagate(False)
            tk.Label(box, text=title, font=(UI_FONT, 14, "bold"), fg=accent, bg=COLORS["card"]).pack(anchor="w", padx=16, pady=(13, 2))
            tk.Label(box, text=subtitle, font=(UI_FONT, 9, "bold"), fg=COLORS["text"], bg=COLORS["card"]).pack(anchor="w", padx=16)
            tk.Label(box, text=body_text, font=(UI_FONT, 9), fg=COLORS["muted"], bg=COLORS["card"], wraplength=430, justify="left").pack(anchor="w", padx=16, pady=(4, 0))
            self._button(box, "PLAY", command, accent).pack(side="bottom", fill="x", padx=14, pady=12)
        arcade.grid_columnconfigure(0, weight=1); arcade.grid_columnconfigure(1, weight=1)

        # Daily mission is compact and scrollable so it never pushes arcade controls off-screen.
        mission = tk.Frame(body, bg=COLORS["card"], highlightthickness=1, highlightbackground=COLORS["border"])
        mission.pack(fill="x", pady=(0, 10))
        name, desc, xp = self.challenge.current_challenge()
        top = tk.Frame(mission, bg=COLORS["card"]); top.pack(fill="x", padx=18, pady=(10, 3))
        tk.Label(top, text="TODAY'S MISSION", font=(UI_FONT, 9, "bold"), fg=COLORS["cyan"], bg=COLORS["card"]).pack(side="left")
        tk.Label(top, text=f"+{xp} XP", font=(UI_FONT, 9, "bold"), fg=COLORS["mint"], bg=COLORS["card"]).pack(side="right")
        row = tk.Frame(mission, bg=COLORS["card"]); row.pack(fill="x", padx=18)
        tk.Label(row, text=name, font=(UI_FONT, 15, "bold"), fg=COLORS["gold"], bg=COLORS["card"]).pack(side="left")
        tk.Label(row, text=desc, font=(UI_FONT, 9), fg=COLORS["text"], bg=COLORS["card"], wraplength=720, justify="left").pack(side="left", padx=(14, 0))
        self._button(mission, "COMPLETE MISSION", self.complete_challenge, COLORS["mint"]).pack(anchor="e", padx=18, pady=(6, 11))

        camera_banner = tk.Frame(body, bg=COLORS["panel2"], highlightthickness=1, highlightbackground=COLORS["border"])
        camera_banner.pack(fill="x", pady=(0, 10))
        left = tk.Frame(camera_banner, bg=COLORS["panel2"]); left.pack(side="left", fill="both", expand=True, padx=18, pady=11)
        tk.Label(left, text="REAL-CAMERA CHALLENGES", font=(UI_FONT, 10, "bold"), fg=COLORS["pink"], bg=COLORS["panel2"]).pack(anchor="w")
        tk.Label(left, text="Use your actual ISL signs — 40%+ confidence + stable detection.", font=(UI_FONT, 9), fg=COLORS["text"], bg=COLORS["panel2"]).pack(anchor="w", pady=(2, 0))
        right = tk.Frame(camera_banner, bg=COLORS["panel2"]); right.pack(side="right", padx=18, pady=10)
        self._button(right, "SIGN TARGET", self.start_challenge_camera, COLORS["pink"]).pack(side="left", padx=4)
        self._button(right, "SCENARIO MISSION", self.start_scenario_mission, COLORS["gold"]).pack(side="left", padx=4)

        bottom = tk.Frame(body, bg=COLORS["bg"]); bottom.pack(fill="x", pady=(0, 20))
        records = tk.Frame(bottom, bg=COLORS["card"], highlightthickness=1, highlightbackground=COLORS["border"])
        records.pack(side="left", fill="both", expand=True, padx=(0, 6))
        tk.Label(records, text="PERSONAL RECORDS", font=(UI_FONT, 9, "bold"), fg=COLORS["muted"], bg=COLORS["card"]).pack(anchor="w", padx=16, pady=(12, 5))
        tk.Label(records, text=f"Flash best: {stats.get('best_flash_score', 0)}  •  Combo: {stats.get('best_flash_combo', 0)}\nReflex best: {stats.get('best_reflex_score', 0)}  •  Sign best: {stats.get('sign_target_best_score', 0)}\nScenario wins: {stats.get('scenario_wins', 0)}  •  Arcade XP: {stats.get('arcade_xp', 0)}", font=(UI_FONT, 9, "bold"), fg=COLORS["text"], bg=COLORS["card"], justify="left").pack(anchor="w", padx=16, pady=(0, 14))

        badge_box = tk.Frame(bottom, bg=COLORS["card"], highlightthickness=1, highlightbackground=COLORS["border"])
        badge_box.pack(side="right", fill="both", expand=True, padx=(6, 0))
        tk.Label(badge_box, text="BADGES", font=(UI_FONT, 9, "bold"), fg=COLORS["pink"], bg=COLORS["card"]).pack(anchor="w", padx=16, pady=(12, 5))
        badges = d.get("badges", [])
        badge_text = "  •  ".join(badges[-6:]) if badges else "No badges yet — win a mission or arcade run to unlock one."
        tk.Label(badge_box, text=badge_text, font=(UI_FONT, 9), fg=COLORS["text"], bg=COLORS["card"], wraplength=420, justify="left").pack(anchor="w", padx=16, pady=(0, 14))

    def complete_challenge(self):
        name, xp = self.challenge.complete_current()
        # complete_current already awards the mission XP and badge. Keep the
        # mission counter here without awarding a second batch of XP.
        self.progress.data["missions_completed"] = int(self.progress.data.get("missions_completed", 0)) + 1
        self.progress.save()
        self.refresh_footer()
        messagebox.showinfo("Mission complete", f"{name} completed. +{xp} XP")
        self.show_challenges()

    def _pick_templates_for_games(self):
        candidates = []
        for item in self.catalog.templates:
            seq = [str(x).upper() for x in item.get("sequence", [])]
            sentence = str(item.get("sentence", "")).strip()
            if len(seq) >= 2 and sentence:
                candidates.append((seq, sentence))
        return candidates

    # --------------------------- Flash Sprint ---------------------------
    def start_flash_sprint(self):
        templates = self._pick_templates_for_games()
        if not templates:
            messagebox.showwarning("Flash Sprint", "No sentence templates are available yet.")
            return
        self.clear(); self.page = "flash_sprint"; self.challenge_mode = "flash"
        self.status_chip.config(text="● FLASH SPRINT", fg=COLORS["cyan"])
        self.challenge_state = {
            "deadline": time.monotonic() + 30.0,
            "score": 0,
            "round": 0,
            "combo": 0,
            "best_combo": 0,
            "templates": templates,
            "current": None,
            "buttons": [],
        }
        self.title_block("Arcade", "Flash Sprint", "Complete as many sentence blanks as you can in 30 seconds. Correct answers build combo multipliers.")
        head = tk.Frame(self.content, bg=COLORS["bg"]); head.pack(fill="x", padx=34, pady=(0, 14))
        self.flash_timer_var = tk.StringVar(value="30.0s")
        self.flash_score_var = tk.StringVar(value="Score 0")
        self.flash_combo_var = tk.StringVar(value="Combo x0")
        self._metric(head, "TIME", self.flash_timer_var, COLORS["cyan"]).pack(side="left", fill="x", expand=True, padx=(0,8))
        self._metric(head, "SCORE", self.flash_score_var, COLORS["mint"]).pack(side="left", fill="x", expand=True, padx=(0,8))
        self._metric(head, "COMBO", self.flash_combo_var, COLORS["gold"]).pack(side="left", fill="x", expand=True)

        self.flash_card = tk.Frame(self.content, bg=COLORS["card"], highlightthickness=1, highlightbackground=COLORS["border"])
        self.flash_card.pack(fill="x", padx=34, pady=10)
        self.flash_prompt = tk.Label(self.flash_card, text="", font=(UI_FONT, 20, "bold"), fg=COLORS["text"], bg=COLORS["card"], wraplength=860, justify="center")
        self.flash_prompt.pack(fill="x", padx=24, pady=(30, 18))
        self.flash_hint = tk.Label(self.flash_card, text="Choose the missing sign word", font=(UI_FONT, 10), fg=COLORS["muted"], bg=COLORS["card"])
        self.flash_hint.pack(pady=(0, 12))
        self.flash_choices = tk.Frame(self.flash_card, bg=COLORS["card"]); self.flash_choices.pack(fill="x", padx=24, pady=(0,24))
        self.flash_feedback = tk.Label(self.content, text="", font=(UI_FONT, 12, "bold"), fg=COLORS["mint"], bg=COLORS["bg"])
        self.flash_feedback.pack(pady=8)
        self._button(self.content, "EXIT CHALLENGE", self.show_challenges, COLORS["muted"]).pack(pady=(4, 24))
        self._flash_next_round()
        self._flash_tick()

    def _flash_next_round(self):
        state = self.challenge_state
        if self.challenge_mode != "flash":
            return
        if time.monotonic() >= state["deadline"] or state["round"] >= 10:
            self._finish_flash_sprint()
            return
        seq, sentence = random.choice(state["templates"])
        answer = seq[-1]
        prefix = " ".join(seq[:-1] + ["____"])
        state["current"] = answer
        state["round"] += 1
        self.flash_prompt.config(text=f"Build: {prefix}\n\nNatural sentence: {sentence}")
        for child in self.flash_choices.winfo_children(): child.destroy()
        choices = {answer}
        words = list(self.catalog.words)
        while len(choices) < min(4, len(words)):
            choices.add(random.choice(words))
        choices = list(choices); random.shuffle(choices)
        for idx, choice in enumerate(choices):
            b = self._button(self.flash_choices, choice, lambda c=choice: self._flash_answer(c), COLORS["cyan"])
            b.grid(row=idx//2, column=idx%2, sticky="ew", padx=6, pady=6)
        self.flash_choices.grid_columnconfigure(0, weight=1); self.flash_choices.grid_columnconfigure(1, weight=1)

    def _flash_answer(self, choice):
        if self.challenge_mode != "flash": return
        state = self.challenge_state
        correct = choice == state.get("current")
        if correct:
            state["combo"] += 1
            state["best_combo"] = max(state["best_combo"], state["combo"])
            base = 10 + min(10, state["combo"] * 2)
            state["score"] += base
            self.flash_feedback.config(text=f"CORRECT  +{base} XP", fg=COLORS["mint"])
            self._award_arcade_xp(base)
        else:
            state["combo"] = 0
            self.flash_feedback.config(text=f"Not quite — the answer was {state.get('current')}", fg=COLORS["danger"])
        self.flash_score_var.set(f"Score {state['score']}")
        self.flash_combo_var.set(f"Combo x{state['combo']}")
        self.challenge_next_id = self.root.after(250, self._flash_next_round)

    def _flash_tick(self):
        if self.challenge_mode != "flash": return
        remaining = max(0.0, self.challenge_state["deadline"] - time.monotonic())
        self.flash_timer_var.set(f"{remaining:0.1f}s")
        if remaining <= 0:
            self._finish_flash_sprint(); return
        self.challenge_timer_id = self.root.after(100, self._flash_tick)

    def _finish_flash_sprint(self):
        if self.challenge_mode != "flash": return
        state = self.challenge_state
        stats = self._challenge_stats()
        stats["games_played"] = int(stats.get("games_played", 0)) + 1
        stats["best_flash_score"] = max(int(stats.get("best_flash_score", 0)), int(state.get("score", 0)))
        stats["best_flash_combo"] = max(int(stats.get("best_flash_combo", 0)), int(state.get("best_combo", 0)))
        self.progress.save()
        self._cancel_challenge_timers()
        self.clear()
        self.page = "flash_result"
        self.title_block("Results", "Flash Sprint Complete", "Your run is saved to Personal Records.")
        box = tk.Frame(self.content, bg=COLORS["card"], highlightthickness=1, highlightbackground=COLORS["border"])
        box.pack(fill="x", padx=34, pady=20)
        tk.Label(box, text=f"{state.get('score', 0)}", font=(UI_FONT, 42, "bold"), fg=COLORS["cyan"], bg=COLORS["card"]).pack(pady=(26,2))
        tk.Label(box, text=f"points  •  best combo {state.get('best_combo',0)}  •  {state.get('round',0)} rounds", font=(UI_FONT, 10), fg=COLORS["muted"], bg=COLORS["card"]).pack(pady=(0,20))
        self._button(box, "PLAY AGAIN", self.start_flash_sprint, COLORS["cyan"]).pack(fill="x", padx=24, pady=(0,10))
        self._button(box, "BACK TO ARENA", self.show_challenges, COLORS["violet"]).pack(fill="x", padx=24, pady=(0,24))

    # ------------------------ Sentence Builder -------------------------
    def start_sentence_builder(self):
        candidates = [x for x in self._pick_templates_for_games() if 3 <= len(x[0]) <= 5]
        if not candidates:
            messagebox.showwarning("Sentence Builder", "No multi-word sentence templates are available yet.")
            return
        self.clear(); self.page = "sentence_builder"; self.challenge_mode = "builder"
        seq, sentence = random.choice(candidates)
        self.challenge_state = {"seq": seq, "sentence": sentence, "selected": [], "buttons": {}}
        self.title_block("Arcade", "Sentence Builder", "Tap the sign words in the correct order, then lock in your sentence.")
        tk.Label(self.content, text=sentence, font=(UI_FONT, 18, "bold"), fg=COLORS["gold"], bg=COLORS["bg"], wraplength=860, justify="center").pack(pady=(0, 12))
        self.builder_selected_var = tk.StringVar(value="Your order: —")
        tk.Label(self.content, textvariable=self.builder_selected_var, font=(UI_FONT, 12, "bold"), fg=COLORS["cyan"], bg=COLORS["bg"], wraplength=860).pack(pady=(0, 18))
        grid = tk.Frame(self.content, bg=COLORS["card"], highlightthickness=1, highlightbackground=COLORS["border"]); grid.pack(fill="x", padx=34, pady=10)
        words = list(seq); random.shuffle(words)
        for i, word in enumerate(words):
            btn = self._button(grid, word, lambda w=word: self._builder_pick(w), COLORS["mint"])
            btn.grid(row=i//3, column=i%3, sticky="ew", padx=7, pady=7)
            self.challenge_state["buttons"][word] = btn
        for i in range(3): grid.grid_columnconfigure(i, weight=1)
        actions = tk.Frame(self.content, bg=COLORS["bg"]); actions.pack(fill="x", padx=34, pady=16)
        self._button(actions, "CHECK SENTENCE", self._builder_check, COLORS["cyan"]).pack(side="left", fill="x", expand=True, padx=(0,6))
        self._button(actions, "RESET", self._builder_reset, COLORS["violet"]).pack(side="left", fill="x", expand=True, padx=6)
        self._button(actions, "EXIT", self.show_challenges, COLORS["muted"]).pack(side="left", fill="x", expand=True, padx=(6,0))
        self.builder_feedback = tk.Label(self.content, text="", font=(UI_FONT, 11, "bold"), fg=COLORS["mint"], bg=COLORS["bg"])
        self.builder_feedback.pack(pady=8)

    def _builder_pick(self, word):
        if self.challenge_mode != "builder": return
        selected = self.challenge_state["selected"]
        if word in selected: return
        selected.append(word)
        self.challenge_state["buttons"][word].config(state="disabled", fg=COLORS["muted"])
        self.builder_selected_var.set("Your order: " + "  →  ".join(selected))

    def _builder_reset(self):
        if self.challenge_mode != "builder": return
        self.challenge_state["selected"] = []
        for btn in self.challenge_state["buttons"].values():
            btn.config(state="normal", fg=COLORS["mint"])
        self.builder_selected_var.set("Your order: —")
        self.builder_feedback.config(text="")

    def _builder_check(self):
        if self.challenge_mode != "builder": return
        seq = self.challenge_state["seq"]
        selected = self.challenge_state["selected"]
        if selected == seq:
            stats = self._challenge_stats()
            stats["games_played"] = int(stats.get("games_played", 0)) + 1
            stats["sentence_builder_wins"] = int(stats.get("sentence_builder_wins", 0)) + 1
            self.progress.add_xp(35)
            self.progress.add_badge("Sentence Builder")
            self.progress.save()
            self.builder_feedback.config(text="PERFECT ORDER  •  +35 XP", fg=COLORS["mint"])
            for btn in self.challenge_state["buttons"].values(): btn.config(state="disabled")
        else:
            self.builder_feedback.config(text="Not yet — check the sign order and try again.", fg=COLORS["danger"])

    # -------------------------- Vocabulary Reflex ----------------------
    def start_reflex_game(self):
        if not self.catalog.words:
            messagebox.showwarning("Vocabulary Reflex", "No vocabulary is available yet.")
            return
        self.clear(); self.page = "reflex"; self.challenge_mode = "reflex"
        self.challenge_state = {"deadline": time.monotonic() + 20.0, "score": 0, "target": None, "hits": 0}
        self.status_chip.config(text="● VOCAB REFLEX", fg=COLORS["violet"])
        self.title_block("Arcade", "Vocabulary Reflex", "A fast target-tap game. Read the target and hit the matching word before time runs out.")
        head = tk.Frame(self.content, bg=COLORS["bg"]); head.pack(fill="x", padx=34, pady=(0, 12))
        self.reflex_timer_var = tk.StringVar(value="20.0s")
        self.reflex_score_var = tk.StringVar(value="0 hits")
        self._metric(head, "TIME", self.reflex_timer_var, COLORS["violet"]).pack(side="left", fill="x", expand=True, padx=(0,8))
        self._metric(head, "SCORE", self.reflex_score_var, COLORS["mint"]).pack(side="left", fill="x", expand=True)
        card = tk.Frame(self.content, bg=COLORS["card"], highlightthickness=1, highlightbackground=COLORS["border"]); card.pack(fill="x", padx=34, pady=12)
        tk.Label(card, text="TARGET", font=(UI_FONT, 9, "bold"), fg=COLORS["muted"], bg=COLORS["card"]).pack(pady=(22,4))
        self.reflex_target_var = tk.StringVar(value="—")
        tk.Label(card, textvariable=self.reflex_target_var, font=(UI_FONT, 32, "bold"), fg=COLORS["violet"], bg=COLORS["card"]).pack(pady=(0,20))
        self.reflex_choices = tk.Frame(card, bg=COLORS["card"]); self.reflex_choices.pack(fill="x", padx=24, pady=(0,24))
        self.reflex_feedback = tk.Label(self.content, text="", font=(UI_FONT, 11, "bold"), fg=COLORS["mint"], bg=COLORS["bg"]); self.reflex_feedback.pack(pady=8)
        self._button(self.content, "EXIT CHALLENGE", self.show_challenges, COLORS["muted"]).pack(pady=(4,24))
        self._reflex_round()
        self._reflex_tick()

    def _reflex_round(self):
        if self.challenge_mode != "reflex": return
        if time.monotonic() >= self.challenge_state["deadline"]:
            self._finish_reflex_game(); return
        target = random.choice(self.catalog.words)
        self.challenge_state["target"] = target
        self.reflex_target_var.set(target)
        for child in self.reflex_choices.winfo_children(): child.destroy()
        choices = {target}
        while len(choices) < min(6, len(self.catalog.words)):
            choices.add(random.choice(self.catalog.words))
        choices = list(choices); random.shuffle(choices)
        for i, choice in enumerate(choices):
            b = self._button(self.reflex_choices, choice, lambda c=choice: self._reflex_answer(c), COLORS["violet"] if choice == target else COLORS["cyan"])
            b.grid(row=i//3, column=i%3, sticky="ew", padx=5, pady=5)
        for i in range(3): self.reflex_choices.grid_columnconfigure(i, weight=1)

    def _reflex_answer(self, choice):
        if self.challenge_mode != "reflex": return
        if choice == self.challenge_state.get("target"):
            self.challenge_state["hits"] += 1
            self.challenge_state["score"] += 1
            self.reflex_feedback.config(text="HIT  +1", fg=COLORS["mint"])
            self.reflex_score_var.set(f"{self.challenge_state['score']} hits")
            self._reflex_round()
        else:
            self.reflex_feedback.config(text="MISS — keep going", fg=COLORS["danger"])

    def _reflex_tick(self):
        if self.challenge_mode != "reflex": return
        remaining = max(0.0, self.challenge_state["deadline"] - time.monotonic())
        self.reflex_timer_var.set(f"{remaining:0.1f}s")
        if remaining <= 0:
            self._finish_reflex_game(); return
        self.challenge_timer_id = self.root.after(100, self._reflex_tick)

    def _finish_reflex_game(self):
        if self.challenge_mode != "reflex": return
        state = self.challenge_state
        xp = int(state.get("score", 0)) * 4
        self._award_arcade_xp(xp)
        stats = self._challenge_stats()
        stats["games_played"] = int(stats.get("games_played", 0)) + 1
        stats["best_reflex_score"] = max(int(stats.get("best_reflex_score", 0)), int(state.get("score", 0)))
        self.progress.save()
        self._cancel_challenge_timers()
        self.clear(); self.page = "reflex_result"
        self.title_block("Results", "Vocabulary Reflex Complete", "Your reaction score is saved to Personal Records.")
        box = tk.Frame(self.content, bg=COLORS["card"], highlightthickness=1, highlightbackground=COLORS["border"]); box.pack(fill="x", padx=34, pady=20)
        tk.Label(box, text=str(state.get("score",0)), font=(UI_FONT, 42, "bold"), fg=COLORS["violet"], bg=COLORS["card"]).pack(pady=(24,2))
        tk.Label(box, text=f"hits  •  +{xp} XP", font=(UI_FONT, 10), fg=COLORS["muted"], bg=COLORS["card"]).pack(pady=(0,20))
        self._button(box, "PLAY AGAIN", self.start_reflex_game, COLORS["violet"]).pack(fill="x", padx=24, pady=(0,10))
        self._button(box, "BACK TO ARENA", self.show_challenges, COLORS["cyan"]).pack(fill="x", padx=24, pady=(0,24))

    # ------------------------- Real Sign Target -------------------------
    def _challenge_templates_for_targets(self):
        words = [str(w).upper() for w in self.catalog.words]
        return [w for w in words if w]

    def start_challenge_camera(self):
        words = self._challenge_templates_for_targets()
        if not words:
            messagebox.showwarning("Sign Target", "No trained vocabulary is available yet.")
            return
        self._start_camera_challenge(
            mode="target",
            title="Sign Target",
            description="Perform the displayed sign. The camera accepts a hit when the model prediction is at least 40% confidence and stable for a few frames.",
            targets=[random.choice(words)],
        )

    def start_scenario_mission(self):
        scenarios = [
            ("HOSPITAL", ["I", "NEED", "DOCTOR"], "Ask for medical help."),
            ("TRAVEL", ["WHERE", "BUS"], "Ask where the bus is."),
            ("HELP", ["I", "NEED", "HELP"], "Ask for immediate assistance."),
            ("FOOD", ["I", "NEED", "FOOD"], "Request food."),
            ("WATER", ["I", "NEED", "WATER"], "Request water."),
        ]
        available = set(self._challenge_templates_for_targets())
        candidates = [x for x in scenarios if all(word in available for word in x[1])]
        if not candidates:
            messagebox.showwarning("Scenario Mission", "Your current trained vocabulary does not contain a complete scenario yet.")
            return
        name, sequence, desc = random.choice(candidates)
        self._start_camera_challenge(
            mode="scenario",
            title=f"Scenario Mission • {name}",
            description=desc + " Perform each target sign in order.",
            targets=sequence,
        )

    def _start_camera_challenge(self, mode, title, description, targets):
        self.clear()
        self.page = "camera_challenge"
        self.challenge_mode = "camera_target" if mode == "target" else "camera_scenario"
        self.status_chip.config(text="● SIGN CHALLENGE", fg=COLORS["pink"])
        self.running = False
        self.worker_stop.set()
        self.worker_error = None
        self.challenge_state = {
            "mode": mode,
            "title": title,
            "targets": list(targets),
            "index": 0,
            "score": 0,
            "hits": 0,
            "deadline": time.monotonic() + (30.0 if len(targets) > 1 else 20.0),
            "last_target": None,
            "stable_count": 0,
            "last_counted_word": None,
            "started": False,
        }
        while True:
            try:
                self.result_queue.get_nowait()
            except queue.Empty:
                break
        self.title_block("Camera Arcade", title, description)

        metrics = tk.Frame(self.content, bg=COLORS["bg"])
        metrics.pack(fill="x", padx=34, pady=(0, 12))
        self.challenge_cam_time = tk.StringVar(value="20.0s")
        self.challenge_cam_score = tk.StringVar(value="0 pts")
        self.challenge_cam_progress = tk.StringVar(value=f"1 / {len(targets)}")
        self._metric(metrics, "TIME", self.challenge_cam_time, COLORS["cyan"]).pack(side="left", fill="x", expand=True, padx=(0,8))
        self._metric(metrics, "SCORE", self.challenge_cam_score, COLORS["mint"]).pack(side="left", fill="x", expand=True, padx=(0,8))
        self._metric(metrics, "TARGET", self.challenge_cam_progress, COLORS["pink"]).pack(side="left", fill="x", expand=True)

        body = tk.Frame(self.content, bg=COLORS["bg"])
        body.pack(fill="both", expand=True, padx=34, pady=(0, 12))
        body.grid_rowconfigure(0, weight=1)
        body.grid_columnconfigure(0, weight=1)
        body.grid_columnconfigure(1, weight=0, minsize=330)

        video_card = tk.Frame(body, bg=COLORS["card"], highlightthickness=1, highlightbackground=COLORS["border"])
        video_card.grid(row=0, column=0, sticky="nsew", padx=(0,8))
        self.challenge_video = tk.Label(
            video_card,
            text="CAMERA READY\nPress START CAMERA",
            bg=COLORS.get("video", COLORS.get("card", COLORS["bg"])), fg=COLORS["muted"],
            font=(UI_FONT, 15, "bold"), justify="center", anchor="center"
        )
        self.challenge_video.pack(fill="both", expand=True, padx=10, pady=10)

        side = tk.Frame(body, bg=COLORS["card"], highlightthickness=1, highlightbackground=COLORS["border"])
        side.grid(row=0, column=1, sticky="nsew")
        tk.Label(side, text="DO THIS SIGN", font=(UI_FONT, 9, "bold"), fg=COLORS["muted"], bg=COLORS["card"]).pack(anchor="w", padx=20, pady=(20,4))
        self.challenge_cam_target = tk.StringVar(value=targets[0])
        tk.Label(side, textvariable=self.challenge_cam_target, font=(UI_FONT, 30, "bold"), fg=COLORS["pink"], bg=COLORS["card"]).pack(anchor="w", padx=20, pady=(0,8))
        self.challenge_cam_hint = tk.StringVar(value="Start the camera, then hold the sign steady")
        tk.Label(side, textvariable=self.challenge_cam_hint, font=(UI_FONT, 10, "bold"), fg=COLORS["text"], bg=COLORS["card"], wraplength=280, justify="left").pack(anchor="w", padx=20, pady=(0,14))
        self.challenge_cam_detected = tk.StringVar(value="Detected: —")
        tk.Label(side, textvariable=self.challenge_cam_detected, font=(UI_FONT, 12, "bold"), fg=COLORS["cyan"], bg=COLORS["card"], wraplength=280, justify="left").pack(anchor="w", padx=20, pady=8)
        self.challenge_cam_feedback = tk.StringVar(value="Camera is ready")
        tk.Label(side, textvariable=self.challenge_cam_feedback, font=(UI_FONT, 10, "bold"), fg=COLORS["mint"], bg=COLORS["card"], wraplength=280, justify="left").pack(anchor="w", padx=20, pady=8)
        self.challenge_start_btn = self._button(side, "START CAMERA", self.start_camera_challenge_stream, COLORS["cyan"])
        self.challenge_start_btn.pack(fill="x", padx=20, pady=(18,8))
        self.challenge_stop_btn = self._button(side, "STOP CAMERA", self.stop_camera_challenge, COLORS["danger"])
        self.challenge_stop_btn.pack(fill="x", padx=20, pady=(0,8))
        self._button(side, "BACK TO ARENA", self.show_challenges, COLORS["violet"]).pack(fill="x", padx=20, pady=(0,20))

        self.challenge_timer_id = None
        self.challenge_next_id = None

    def start_camera_challenge_stream(self):
        if self.page != "camera_challenge" or self.running:
            return
        if self.translator is None or getattr(self.translator, "camera_pipeline", None) is None:
            self.challenge_cam_feedback.set("Camera pipeline is not available")
            return
        self.running = True
        self.challenge_state["started"] = True
        self.challenge_state["deadline"] = time.monotonic() + (30.0 if len(self.challenge_state["targets"]) > 1 else 20.0)
        self.worker_stop.clear()
        self.worker_error = None
        while True:
            try:
                self.result_queue.get_nowait()
            except queue.Empty:
                break
        self.challenge_cam_feedback.set("Camera running — perform the target sign")
        self.challenge_cam_hint.set("Keep the sign steady for 3 matching frames")
        self.challenge_start_btn.config(state="disabled")
        self.challenge_stop_btn.config(state="normal")
        self.status_chip.config(text="● CAMERA LIVE", fg=COLORS["cyan"])
        self.cap_thread = threading.Thread(target=self._challenge_camera_worker, daemon=True)
        self.cap_thread.start()
        self._schedule_camera_challenge_poll()
        self._schedule_camera_challenge_tick()

    def _challenge_camera_worker(self):
        pipeline = self.translator.camera_pipeline
        try:
            starter = getattr(pipeline, "start", None)
            if callable(starter):
                starter()
            while not self.worker_stop.is_set():
                # Use the recognizer directly for challenges. This avoids
                # speaking every target and keeps the challenge independent
                # from the sentence/TTS pipeline.
                result = pipeline.process()
                if result is not None:
                    try:
                        self.result_queue.put_nowait(result)
                    except queue.Full:
                        try:
                            self.result_queue.get_nowait()
                        except queue.Empty:
                            pass
                        try:
                            self.result_queue.put_nowait(result)
                        except queue.Full:
                            pass
                time.sleep(0.015)
        except Exception as exc:
            self.worker_error = exc
            try:
                self.result_queue.put_nowait({"_worker_error": exc})
            except queue.Full:
                pass
        finally:
            stopper = getattr(pipeline, "stop", None)
            if callable(stopper):
                try:
                    stopper()
                except Exception:
                    pass

    def _schedule_camera_challenge_poll(self):
        if self.page != "camera_challenge" or not self.running:
            return
        self.challenge_next_id = self.root.after(35, self.poll_camera_challenge)

    def _schedule_camera_challenge_tick(self):
        if self.page != "camera_challenge" or not self.running:
            return
        self.challenge_timer_id = self.root.after(100, self._camera_challenge_tick)

    def _camera_challenge_tick(self):
        if self.page != "camera_challenge" or not self.running:
            return
        remaining = max(0.0, self.challenge_state.get("deadline", time.monotonic()) - time.monotonic())
        self.challenge_cam_time.set(f"{remaining:0.1f}s")
        if remaining <= 0:
            self._finish_camera_challenge(False)
            return
        self._schedule_camera_challenge_tick()

    def _update_challenge_frame(self, frame):
        if frame is None or Image is None or ImageTk is None:
            return False
        try:
            import cv2
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            image = Image.fromarray(rgb)
            w = max(360, self.challenge_video.winfo_width())
            h = max(300, self.challenge_video.winfo_height())
            image.thumbnail((w - 18, h - 18))
            self.challenge_photo = ImageTk.PhotoImage(image=image)
            self.challenge_video.config(image=self.challenge_photo, text="")
            return True
        except Exception as exc:
            self.challenge_cam_feedback.set(f"Preview error: {type(exc).__name__}")
            return False

    def poll_camera_challenge(self):
        if self.page != "camera_challenge" or not self.running:
            return
        latest = None
        try:
            while True:
                latest = self.result_queue.get_nowait()
        except queue.Empty:
            pass

        if latest is not None:
            error = latest.get("_worker_error") if isinstance(latest, dict) else None
            if error is not None:
                self.challenge_cam_feedback.set(f"Camera error: {type(error).__name__}: {error}")
                self.stop_camera_challenge()
                return

            frame = latest.get("frame")
            if frame is None:
                frame = latest.get("display_frame")
            if frame is None:
                frame = latest.get("annotated_frame")
            if frame is None and self.translator is not None:
                pipeline = getattr(self.translator, "camera_pipeline", None)
                frame = getattr(pipeline, "latest_frame", None)
            if frame is not None:
                self._update_challenge_frame(frame)

            label = latest.get("label")
            conf = latest.get("confidence")
            if label and isinstance(conf, (int, float)):
                word = str(label).upper()
                self.challenge_cam_detected.set(f"Detected: {word}  •  {conf:.0%}")
                target = self.challenge_state["targets"][self.challenge_state["index"]]
                if conf >= 0.40 and word == target:
                    if self.challenge_state.get("last_target") == word:
                        self.challenge_state["stable_count"] += 1
                    else:
                        self.challenge_state["last_target"] = word
                        self.challenge_state["stable_count"] = 1
                    self.challenge_cam_feedback.set(f"TARGET MATCH  {self.challenge_state['stable_count']}/3 — keep holding")
                    if self.challenge_state["stable_count"] >= 3:
                        self._camera_challenge_hit()
                else:
                    self.challenge_state["last_target"] = word
                    self.challenge_state["stable_count"] = 0
                    target_text = self.challenge_state["targets"][self.challenge_state["index"]]
                    self.challenge_cam_feedback.set(f"Looking for {target_text} • Need ≥40% confidence")
            else:
                self.challenge_cam_detected.set("Detected: —")
                self.challenge_cam_feedback.set("Show one hand clearly to the camera")

        self._schedule_camera_challenge_poll()

    def _camera_challenge_hit(self):
        state = self.challenge_state
        target = state["targets"][state["index"]]
        state["hits"] += 1
        state["score"] += 100 + max(0, int(max(0, state["deadline"] - time.monotonic())))
        state["stable_count"] = 0
        state["last_target"] = None
        self.challenge_cam_score.set(f"{state['score']} pts")
        self.progress.mark_sign(target)
        next_index = state["index"] + 1
        if next_index >= len(state["targets"]):
            self._finish_camera_challenge(True)
            return
        self.challenge_cam_hint.set("Nice! Get ready for the next sign.")
        state["index"] = next_index
        self.challenge_cam_progress.set(f"{next_index + 1} / {len(state['targets'])}")
        self.challenge_cam_target.set(state["targets"][next_index])
        self.challenge_cam_feedback.set("Target cleared! Hold the next sign for 3 frames.")

    def stop_camera_challenge(self):
        self.running = False
        self.worker_stop.set()
        self._cancel_challenge_timers()
        if self.translator is not None:
            stopper = getattr(self.translator.camera_pipeline, "stop", None)
            if callable(stopper):
                try:
                    stopper()
                except Exception:
                    pass
        if hasattr(self, "challenge_start_btn") and self.challenge_start_btn.winfo_exists():
            self.challenge_start_btn.config(state="normal")
        if hasattr(self, "challenge_stop_btn") and self.challenge_stop_btn.winfo_exists():
            self.challenge_stop_btn.config(state="disabled")
        if hasattr(self, "challenge_video") and self.challenge_video.winfo_exists():
            self.challenge_video.config(image="", text="CAMERA STOPPED\nPress START CAMERA")
        self.challenge_photo = None
        if self.page == "camera_challenge":
            self.status_chip.config(text="● SIGN CHALLENGE", fg=COLORS["pink"])
            self.challenge_cam_feedback.set("Camera stopped")

    def _finish_camera_challenge(self, success):
        if self.page != "camera_challenge":
            return
        state = dict(self.challenge_state)
        self.running = False
        self.worker_stop.set()
        self._cancel_challenge_timers()
        if self.translator is not None:
            stopper = getattr(self.translator.camera_pipeline, "stop", None)
            if callable(stopper):
                try:
                    stopper()
                except Exception:
                    pass
        xp = 20 + int(state.get("hits", 0)) * 10 if success else int(state.get("hits", 0)) * 5
        self._award_arcade_xp(xp)
        stats = self._challenge_stats()
        stats["games_played"] = int(stats.get("games_played", 0)) + 1
        stats["sign_target_wins"] = int(stats.get("sign_target_wins", 0)) + (1 if success else 0)
        stats["sign_target_best_score"] = max(int(stats.get("sign_target_best_score", 0)), int(state.get("score", 0)))
        if success:
            self.progress.add_badge("Sign Target")
            if state.get("mode") == "scenario":
                stats["scenario_wins"] = int(stats.get("scenario_wins", 0)) + 1
                self.progress.add_badge("Scenario Mission")
        self.progress.save()
        self.clear()
        self.page = "camera_challenge_result"
        self.status_chip.config(text="● ARCADE READY", fg=COLORS["violet"])
        self.title_block("Results", state.get("title", "Sign Challenge"), "Your real-camera challenge result is saved to your progress.")
        box = tk.Frame(self.content, bg=COLORS["card"], highlightthickness=1, highlightbackground=COLORS["border"])
        box.pack(fill="x", padx=34, pady=20)
        tk.Label(box, text="COMPLETE" if success else "TIME UP", font=(UI_FONT, 26, "bold"), fg=COLORS["mint"] if success else COLORS["danger"], bg=COLORS["card"]).pack(pady=(24,8))
        tk.Label(box, text=f"{state.get('score',0)} points  •  {state.get('hits',0)}/{len(state.get('targets',[]))} targets  •  +{xp} XP", font=(UI_FONT, 12, "bold"), fg=COLORS["text"], bg=COLORS["card"]).pack(pady=(0,20))
        self._button(box, "PLAY AGAIN", self.start_challenge_camera if state.get("mode") == "target" else self.start_scenario_mission, COLORS["cyan"]).pack(fill="x", padx=24, pady=(0,10))
        self._button(box, "BACK TO ARENA", self.show_challenges, COLORS["violet"]).pack(fill="x", padx=24, pady=(0,24))

    def start_quiz(self):
        if not self.catalog.words:
            messagebox.showwarning("Quiz", "No vocabulary is available yet.")
            return
        self.quiz_answer = random.choice(self.catalog.words)
        choices = {self.quiz_answer}
        while len(choices) < min(4, len(self.catalog.words)):
            choices.add(random.choice(self.catalog.words))
        choices = list(choices); random.shuffle(choices)

        self.clear(); self.page = "quiz"
        self.title_block("Quick Challenge", "Sign Vocabulary Quiz", "Select the word that matches the target vocabulary item. Use Learn Signs when you need to review.")
        box = tk.Frame(self.content, bg=COLORS["card"], highlightthickness=1, highlightbackground=COLORS["border"])
        box.pack(fill="x", padx=34, pady=20)
        tk.Label(box, text="TARGET SIGN", font=(UI_FONT, 9, "bold"), fg=COLORS["cyan"], bg=COLORS["card"]).pack(pady=(24,5))
        tk.Label(box, text=self.quiz_answer, font=(UI_FONT, 32, "bold"), fg=COLORS["text"], bg=COLORS["card"]).pack(pady=(0,20))
        tk.Label(box, text="Choose the matching vocabulary word:", font=(UI_FONT, 11), fg=COLORS["muted"], bg=COLORS["card"]).pack(pady=(0,12))
        grid = tk.Frame(box, bg=COLORS["card"]); grid.pack(fill="x", padx=24, pady=(0,24))
        for i, choice in enumerate(choices):
            self._button(grid, choice, lambda c=choice: self.answer_quiz(c), COLORS["mint"] if i==0 else COLORS["cyan"]).grid(row=i//2, column=i%2, sticky="ew", padx=6, pady=6)
        grid.grid_columnconfigure(0, weight=1); grid.grid_columnconfigure(1, weight=1)
        self._button(box, "OPEN LEARNING LAB", self.show_learn, COLORS["violet"]).pack(fill="x", padx=24, pady=(0,22))

    def answer_quiz(self, choice):
        correct = choice == getattr(self, "quiz_answer", None)
        self.progress.record_quiz(correct)
        if correct:
            messagebox.showinfo("Correct", "Correct answer. +20 XP")
        else:
            messagebox.showinfo("Keep practicing", f"The target was {getattr(self, 'quiz_answer', 'unknown')}.")
        self.show_challenges()

    def show_emergency(self):
        self.clear(); self.page = "emergency"; self.status_chip.config(text="● EMERGENCY READY", fg=COLORS["danger"])
        self.title_block("Priority Access", "Emergency Mode", "Large, high-contrast actions for situations where communication needs to be immediate.")

        # Emergency action cards
        grid = tk.Frame(self.content, bg=COLORS["bg"]); grid.pack(fill="x", padx=34, pady=(12,10))
        for i, (label, msg) in enumerate([
            ("CALL FOR HELP", "EMERGENCY: I need immediate help."),
            ("AMBULANCE", "EMERGENCY: I need an ambulance."),
            ("POLICE", "EMERGENCY: I need police assistance."),
            ("FIRE", "EMERGENCY: There is a fire. Evacuate immediately."),
        ]):
            b = tk.Button(grid, text=label, command=lambda m=msg: self.trigger_emergency(m), relief="flat", bd=0, bg=COLORS["danger"], fg="white", activebackground="#B73F54", font=(UI_FONT, 14, "bold"), cursor="hand2")
            b.grid(row=i//2, column=i%2, sticky="nsew", padx=8, pady=8, ipady=12)
        grid.grid_columnconfigure(0, weight=1); grid.grid_columnconfigure(1, weight=1)

        # Maps panel: opens Google Maps searches in the user's browser.
        maps_box = tk.Frame(self.content, bg=COLORS["card"], highlightthickness=1, highlightbackground=COLORS["border"])
        maps_box.pack(fill="x", padx=34, pady=(8,12))
        tk.Label(maps_box, text="EMERGENCY MAPS", font=(UI_FONT, 11, "bold"), fg=COLORS["cyan"], bg=COLORS["card"]).pack(anchor="w", padx=18, pady=(14,4))
        tk.Label(maps_box, text="Open nearby emergency locations in your browser. Maps can use your device/browser location when permitted.", wraplength=820, justify="left", font=(UI_FONT, 9), fg=COLORS["muted"], bg=COLORS["card"]).pack(anchor="w", padx=18, pady=(0,10))
        map_row = tk.Frame(maps_box, bg=COLORS["card"]); map_row.pack(fill="x", padx=18, pady=(0,16))
        map_items = [
            ("NEARBY HOSPITALS", "https://www.google.com/maps/search/hospitals+near+me"),
            ("NEARBY POLICE", "https://www.google.com/maps/search/police+stations+near+me"),
            ("NEARBY PHARMACIES", "https://www.google.com/maps/search/pharmacies+near+me"),
            ("OPEN EMERGENCY MAP", "https://www.google.com/maps/search/emergency+services+near+me"),
        ]
        for i, (label, url) in enumerate(map_items):
            self._button(map_row, label, lambda u=url: webbrowser.open(u), COLORS["violet"] if i == 3 else COLORS["cyan"]).grid(row=i//2, column=i%2, sticky="ew", padx=4, pady=4)
        map_row.grid_columnconfigure(0, weight=1); map_row.grid_columnconfigure(1, weight=1)

        note = tk.Frame(self.content, bg=COLORS["panel"])
        note.pack(fill="x", padx=34, pady=(0,10))
        tk.Label(note, text="MAPS OPEN IN BROWSER", font=(UI_FONT, 9, "bold"), fg=COLORS["gold"], bg=COLORS["panel"]).pack(anchor="w", padx=14, pady=(10,2))
        tk.Label(note, text="The app does not automatically place an emergency call or share your location.", font=(UI_FONT, 9), fg=COLORS["muted"], bg=COLORS["panel"]).pack(anchor="w", padx=14, pady=(0,10))

        self._button(self.content, "DISMISS EMERGENCY ALERT", self.dismiss_emergency, COLORS["mint"]).pack(fill="x", padx=34, pady=(0,18))

    def trigger_emergency(self, message):
        if self.speech_engine:
            self.speech_engine.speak(message)
        messagebox.showwarning("Emergency message", message)

    def show_settings(self):
        self.clear(); self.page = "settings"
        self.title_block("Controls", "Settings", "Emergency safeguards and application controls. Mouse and keyboard controls remain available.")
        box = tk.Frame(self.content, bg=COLORS["card"], highlightthickness=1, highlightbackground=COLORS["border"]); box.pack(fill="x", padx=34, pady=20)
        tk.Label(box, text="EMERGENCY SAFETY", font=(UI_FONT, 12, "bold"), fg=COLORS["danger"], bg=COLORS["card"]).pack(anchor="w", padx=20, pady=(8,4))
        tk.Label(box, text="Emergency detection creates an in-app high-visibility alert and reads the message aloud. It does not place an external emergency call automatically.", wraplength=720, justify="left", font=(UI_FONT, 10), fg=COLORS["muted"], bg=COLORS["card"]).pack(anchor="w", padx=20, pady=(0,18))

    def handle_detected_emergency(self, message):
        message = str(message or "").strip()
        if not message:
            return

        # Emergency results can be present in many consecutive camera frames.
        # Speak and activate the alert only once for the same event.
        same_event = self.emergency_active and self.emergency_message == message
        self.emergency_active = True
        self.emergency_message = message
        self.status_chip.config(text="● EMERGENCY", fg=COLORS["danger"])
        if hasattr(self, 'live_emergency') and self.page == 'live':
            self.live_emergency.set(message)
        if hasattr(self, 'two_status') and self.page == 'two':
            self.two_status.config(text=message)

        if not same_event and self.speech_engine:
            try:
                self.speech_engine.speak(message)
            except Exception:
                pass

    def dismiss_emergency(self):
        self.emergency_active = False
        self.emergency_message = ""
        if self.page in ('live', 'two'):
            self.status_chip.config(text="● LIVE" if self.running else "● READY", fg=COLORS["cyan"] if self.running else COLORS["mint"])
        if hasattr(self, 'live_emergency'):
            self.live_emergency.set("")

def launch(root, translator=None, speech_engine=None):
    return AuroraUI(root, translator=translator, speech_engine=speech_engine)
