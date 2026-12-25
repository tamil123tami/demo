"""Evaluate Module 4 TranslationValidator against:
1. Known bad outputs recorded in `docs/module1_known_issues.md` (200M & 1B)
2. Good / clean Tamil notifications (testing for false alarms)
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from app.validation import TranslationValidator  # noqa: E402


def main() -> None:
    validator = TranslationValidator()

    known_bad_cases = [
        {
            "id": "fintech_refund_processed (1B)",
            "source_en": "A refund of ₹1,200 for order #ORD-5520 has been credited to your bank account.",
            "tamil_ta": "#ORD-5520 ஆர்டருக்கு 1,200 ரூபாய் உங்கள் வங்கிக் கணக்கில் வரவு வைக்கப்பட்டுள்ளது.",
            "brands": (),
            "known_bug": "Dropped 'refund'; changed ₹1,200 -> 1,200 ரூபாய்",
        },
        {
            "id": "fintech_bill_due (1B)",
            "source_en": "Reminder: Your electricity bill of ₹1,840 is due on Dec 30. Pay now to avoid late fees.",
            "tamil_ta": "நினைவூட்டல்: உங்கள் மின்சார கட்டணமான ₹1,840 டிசம்பர் 30 அன்று செலுத்தப்பட உள்ளது. தாமதக் கட்டணத்தைத் தவிர்க்க இப்போது பணம் செலுத்துங்கள்.",
            "brands": (),
            "known_bug": "Says bill is 'about to be paid' instead of 'must be paid by'",
        },
        {
            "id": "fintech_bill_due (200M)",
            "source_en": "Reminder: Your electricity bill of ₹1,840 is due on Dec 30. Pay now to avoid late fees.",
            "tamil_ta": "நினைவூட்டுங்கள்: டிசம்பர் 30ஆம் தேதி உங்கள் மின்சார கட்டணமான 1,840 ரூபாய் செலுத்த வேண்டும். தாமதக் கட்டணத்தைத் தவிர்க்க இப்போது பணம் செலுத்துங்கள்.",
            "brands": (),
            "known_bug": "Reminder translated as request ('நினைவூட்டுங்கள்:'); ₹1,840 -> 1,840 ரூபாய்",
        },
        {
            "id": "fintech_payment_failed (200M)",
            "source_en": "Your payment of ₹750 failed due to insufficient balance. Any debited amount will be refunded within 3 business days.",
            "tamil_ta": "போதுமான இருப்பு இல்லாததால் நீங்கள் செலுத்திய ₹750 செலுத்தத் தவறிவிட்டது. எந்தவொரு டெபிட் தொகையும் 3 வணிக நாட்களுக்குள் திருப்பித் தரப்படும்.",
            "brands": (),
            "known_bug": "Self-contradictory phrasing ('paid ₹750 failed to pay')",
        },
        {
            "id": "fintech_payment_failed (1B)",
            "source_en": "Your payment of ₹750 failed due to insufficient balance. Any debited amount will be refunded within 3 business days.",
            "tamil_ta": "போதுமான இருப்பு இல்லாததால் நீங்கள் ₹750 செலுத்த தவறிவிட்டீர்கள். எந்தவொரு டெபிட் தொகையும் 3 வேலை நாட்களுக்குள் திருப்பித் தரப்படும்.",
            "brands": (),
            "known_bug": "User-blaming tone ('you failed to pay')",
        },
        {
            "id": "ecom_cart_reminder (1B)",
            "source_en": "Hi Meena, you left 2 items in your cart. Complete your purchase before stock runs out.",
            "tamil_ta": "வணக்கம் மீனா, நீங்கள் உங்கள் வண்டியில் 2 பொருட்களை விட்டுவிட்டீர்கள். பங்கு முடிவதற்குள் உங்கள் வாங்குதலை முடிக்கவும்.",
            "brands": (),
            "known_bug": "'stock' translated as 'பங்கு' (share) instead of 'கையிருப்பு'",
        },
        {
            "id": "edu_assignment_due (1B)",
            "source_en": "Reminder: Submit your Python Programming assignment before 8:00 PM today.",
            "tamil_ta": "நினைவூட்டல்: உங்கள் பைதான் நிரலாக்க வேலையை இன்று இரவு 8 மணிக்கு முன் சமர்ப்பிக்கவும்.",
            "brands": (),
            "known_bug": "'assignment' translated as 'வேலையை' (job)",
        },
        {
            "id": "auth_welcome (1B unmasked brand)",
            "source_en": "Welcome to TamilPay, Priya! Your account is now verified and ready to use.",
            "tamil_ta": "தமிழ் பே-க்கு வரவேற்கிறேன், பிரியா! உங்கள் கணக்கு இப்போது சரிபார்க்கப்பட்டு பயன்படுத்த தயாராக உள்ளது.",
            "brands": ("TamilPay",),
            "known_bug": "Brand TamilPay transliterated + 1st-person 'வரவேற்கிறேன்'",
        },
        {
            "id": "fintech_payment_success (1B unmasked static ID)",
            "source_en": "Your payment of ₹2,500.00 to Chennai Metro was successful. Transaction ID: TXN99812.",
            "tamil_ta": "சென்னை மெட்ரோவுக்கு நீங்கள் செலுத்திய ₹2,500.00 பணம் வெற்றிகரமாக செலுத்தப்பட்டது. பரிவர்த்தனை ஐடி: டிஎக்ஸ்என்99812.",
            "brands": (),
            "known_bug": "Static code TXN99812 transliterated to டிஎக்ஸ்என்99812",
        },
    ]

    good_cases = [
        {
            "id": "good_short_otp",
            "source_en": "Your OTP is {otp}. Valid for {minutes} minutes.",
            "tamil_ta": "உங்கள் OTP {otp}. இது {minutes} நிமிடங்களுக்கு செல்லும்.",
            "brands": (),
        },
        {
            "id": "good_password_reset",
            "source_en": "Hi {user_name}, your password has been changed successfully.",
            "tamil_ta": "வணக்கம் {user_name}, உங்கள் கடவுச்சொல் வெற்றிகரமாக மாற்றப்பட்டுள்ளது.",
            "brands": (),
        },
        {
            "id": "good_refund_corrected",
            "source_en": "A refund of ₹1,200 for order #ORD-5520 has been credited to your bank account.",
            "tamil_ta": "#ORD-5520 ஆர்டருக்கான ₹1,200 ரீஃபண்ட் உங்கள் வங்கிக் கணக்கில் வரவு வைக்கப்பட்டுள்ளது.",
            "brands": (),
        },
        {
            "id": "good_stock_corrected",
            "source_en": "Hi {user_name}, you left {item_count} items in your cart. Complete your purchase before stock runs out.",
            "tamil_ta": "வணக்கம் {user_name}, உங்கள் கார்ட்டில் {item_count} பொருட்கள் உள்ளன. கையிருப்பு முடிவதற்குள் வாங்கவும்.",
            "brands": (),
        },
        {
            "id": "good_assignment_corrected",
            "source_en": "Reminder: Submit your {course_name} assignment before {deadline}.",
            "tamil_ta": "நினைவூட்டல்: உங்கள் {course_name} ஒப்படைப்பை {deadline} முன் சமர்ப்பிக்கவும்.",
            "brands": (),
        },
        {
            "id": "good_tamilpay_welcome",
            "source_en": "Welcome to TamilPay, {user_name}! Your account is now verified.",
            "tamil_ta": "TamilPay-க்கு வரவேற்கிறோம், {user_name}! உங்கள் கணக்கு இப்போது சரிபார்க்கப்பட்டது.",
            "brands": ("TamilPay",),
        },
    ]

    bad_eval = []
    for c in known_bad_cases:
        rep = validator.validate(
            c["source_en"], c["tamil_ta"], brand_names=c["brands"], channel="sms"
        )
        bad_eval.append(
            {
                "id": c["id"],
                "known_bug": c["known_bug"],
                "passed": rep.passed,
                "status": rep.status,
                "errors": [f"{e.code}: {e.message}" for e in rep.errors],
                "warnings": [f"{w.code}: {w.message}" for w in rep.warnings],
                "metrics": rep.metrics,
            }
        )

    good_eval = []
    for c in good_cases:
        rep_sms = validator.validate(
            c["source_en"], c["tamil_ta"], brand_names=c["brands"], channel="sms"
        )
        rep_push = validator.validate(
            c["source_en"], c["tamil_ta"], brand_names=c["brands"], channel="push"
        )
        good_eval.append(
            {
                "id": c["id"],
                "passed_sms": rep_sms.passed,
                "sms_warnings": [f"{w.code}: {w.message}" for w in rep_sms.warnings],
                "push_errors": [f"{e.code}: {e.message}" for e in rep_push.errors],
                "push_warnings": [f"{w.code}: {w.message}" for w in rep_push.warnings],
                "status": rep_sms.status,
                "metrics_sms": rep_sms.metrics,
            }
        )

    out_dir = ROOT / "outputs"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "module4_known_issues_eval.json").write_text(
        json.dumps({"known_bad": bad_eval, "good_cases": good_eval}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print("=== KNOWN BAD OUTPUTS EVALUATION ===")
    for row in bad_eval:
        print(f"- {row['id']} | passed={row['passed']} | status={row['status']}")
        print(f"  known_bug: {row['known_bug']}")
        print(f"  errors   : {row['errors']}")
        print(f"  warnings : {row['warnings']}")

    print("\n=== GOOD SENTENCES (FALSE ALARM CHECK) ===")
    for row in good_eval:
        print(
            f"- {row['id']} | passed={row['passed_sms']} | status={row['status']} "
            f"| chars={row['metrics_sms']['char_count']} (sms_parts={row['metrics_sms']['sms_parts']})"
        )
        print(f"  sms_warnings  : {row['sms_warnings']}")
        print(f"  push_errors   : {row['push_errors']}")
        print(f"  push_warnings : {row['push_warnings']}")


if __name__ == "__main__":
    main()
