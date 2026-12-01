"""
Automated Alert Engine
Handles:
1. Local Audio Siren / Horn / TTS Voice Announcement
2. Automated Phone Call & SMS Dispatch (Twilio / Webhook / Local Simulation)
"""

import time
import threading
from typing import Dict, Any, List, Optional
import os

class AlertEngine:
    def __init__(self, twilio_sid: Optional[str] = None, 
                 twilio_auth: Optional[str] = None, 
                 from_number: Optional[str] = None,
                 guard_phone: str = "+919876543210"):
        self.twilio_sid = twilio_sid or os.getenv("TWILIO_ACCOUNT_SID")
        self.twilio_auth = twilio_auth or os.getenv("TWILIO_AUTH_TOKEN")
        self.from_number = from_number or os.getenv("TWILIO_FROM_NUMBER")
        self.guard_phone = guard_phone
        
        self.siren_active = False
        self.last_call_time = 0
        self.cooldown_sec = 20 # Avoid spamming calls repeatedly
        self.alert_history: List[Dict[str, Any]] = []

    def trigger_siren(self, duration_sec: int = 4):
        """Activates audible alarm/buzzer."""
        if self.siren_active:
            return
        self.siren_active = True
        
        def _play_siren():
            try:
                import winsound
                # Play alternating frequency siren on Windows
                for _ in range(duration_sec * 2):
                    if not self.siren_active:
                        break
                    winsound.Beep(1200, 250)
                    winsound.Beep(800, 250)
            except Exception:
                pass
            finally:
                self.siren_active = False

        t = threading.Thread(target=_play_siren, daemon=True)
        t.start()

    def stop_siren(self):
        self.siren_active = False

    def dispatch_call_alert(self, reason: str, details: str) -> Dict[str, Any]:
        """
        Dispatches an automated phone call alert to the gatekeeper/security room.
        """
        now = time.time()
        if now - self.last_call_time < self.cooldown_sec:
            return {"status": "cooldown", "message": "Call cooldown active"}

        self.last_call_time = now
        timestamp = time.strftime("%Y-%m-%d %H:%M:%S")

        call_record = {
            "id": len(self.alert_history) + 1,
            "timestamp": timestamp,
            "recipient": self.guard_phone,
            "reason": reason,
            "details": details,
            "status": "DISPATCHED",
            "provider": "SIMULATION"
        }

        # If Twilio credentials provided, make real phone call
        if self.twilio_sid and self.twilio_auth and self.from_number:
            try:
                from twilio.rest import Client
                client = Client(self.twilio_sid, self.twilio_auth)
                twiml_msg = f"<Response><Say voice='alice'>Urgent alert at railway crossing. {reason}. {details}. Please respond immediately.</Say></Response>"
                call = client.calls.create(
                    twiml=twiml_msg,
                    to=self.guard_phone,
                    from_=self.from_number
                )
                call_record["provider"] = "TWILIO"
                call_record["call_sid"] = call.sid
                call_record["status"] = "RINGING"
                print(f"[ALERT] Real Twilio call placed to {self.guard_phone}: SID {call.sid}")
            except Exception as e:
                print(f"[ALERT] Twilio call failed: {e}. Falling back to simulation.")
                call_record["error"] = str(e)
        else:
            print(f"\n[ALERT SIMULATOR] >>> INCOMING CALL TO GUARD ({self.guard_phone}) <<<")
            print(f"  Reason: {reason}")
            print(f"  Message: '{details}'")
            print(f"  Time: {timestamp}\n")

        self.alert_history.insert(0, call_record)
        if len(self.alert_history) > 50:
            self.alert_history.pop()

        return call_record

    def get_history(self) -> List[Dict[str, Any]]:
        return self.alert_history
