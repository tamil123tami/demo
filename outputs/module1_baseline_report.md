# Module 1 Baseline Report — IndicTrans2 (EN -> TA)

## Environment & Performance Summary
- **Model:** `ai4bharat/indictrans2-en-indic-dist-200M`
- **Device:** `cuda` (NVIDIA GeForce RTX 4050 Laptop GPU)
- **Load Time:** 3459.15 ms
- **Peak VRAM:** 1447.73 MB
- **Samples Tested:** 20
- **Tamil Unicode Present:** 20/20
- **Avg Single-Notification Latency:** 482.73 ms
- **Batch (20 items) Total / Per-item:** 23128.88 ms / 1156.44 ms

## 20-Notification Review Table

| ID | English | Tamil output | Latency (ms) | meaning correct | sounds natural | my correction |
|---|---|---|---:|---|---|---|
| `auth_otp` | Your verification code is 482910. It is valid for 10 minutes. Do not share it with anyone. | உங்கள் சரிபார்ப்பு குறியீடு 482910 ஆகும். இது 10 நிமிடங்களுக்கு செல்லுபடியாகும். அதை யாருடனும் பகிர்ந்து கொள்ள வேண்டாம். | 527.14 |  |  |  |
| `auth_login_alert` | New login detected on your account from Chrome on Windows in Chennai. If this was not you, reset your password immediately. | சென்னையில் உள்ள விண்டோஸில் உள்ள குரோமில் இருந்து உங்கள் கணக்கில் புதிய உள்நுழைவு கண்டறியப்பட்டது. இது நீங்கள் இல்லையென்றால், உங்கள் கடவுச்சொல்லை உடனடியாக மீட்டமைக்கவும். | 681.55 |  |  |  |
| `auth_password_reset` | Hi Arun, your password has been changed successfully. | வணக்கம் அருண், உங்கள் கடவுச்சொல் வெற்றிகரமாக மாற்றப்பட்டுள்ளது. | 302.05 |  |  |  |
| `auth_welcome` | Welcome to PayFlow, Priya! Your account is now verified and ready to use. | பேஃப்ளோக்கு வரவேற்கிறேன், பிரியா! உங்கள் கணக்கு இப்போது சரிபார்க்கப்பட்டு பயன்படுத்த தயாராக உள்ளது. | 475.73 |  |  |  |
| `ecom_order_placed` | Thank you Karthik! Your order #ORD-1024 has been placed successfully. | நன்றி கார்த்திக்! உங்கள் ஆர்டர் #ORD-1024 வெற்றிகரமாக வைக்கப்பட்டுள்ளது. | 404.1 |  |  |  |
| `ecom_order_shipped` | Hello Divya, your order #ORD-8841 worth ₹1,499 has been shipped. Expected delivery: Dec 28. | வணக்கம் திவ்யா, உங்கள் ஆர்டர் ₹1,499 மதிப்புள்ள #ORD-8841 அனுப்பப்பட்டுள்ளது. டெலிவரி எதிர்பார்க்கப்படுகிறதுஃ டிசம்பர் 28. | 641.31 |  |  |  |
| `ecom_out_for_delivery` | Your order #ORD-8841 is out for delivery today. Share delivery PIN 7392 with the agent. | உங்கள் ஆர்டர் #ORD-8841 இன்று டெலிவரி செய்யப்படுகிறது. டெலிவரி பின் 7392 முகவருடன் பகிர்ந்து கொள்ளுங்கள். | 557.83 |  |  |  |
| `ecom_order_delivered` | Your order #ORD-8841 has been delivered. Thank you for shopping with us! | உங்கள் ஆர்டர் #ORD-8841 வழங்கப்பட்டுள்ளது. எங்களுடன் ஷாப்பிங் செய்ததற்கு நன்றி! | 439.99 |  |  |  |
| `ecom_cart_reminder` | Hi Meena, you left 2 items in your cart. Complete your purchase before stock runs out. | வணக்கம் மீனா, நீங்கள் உங்கள் வண்டியில் 2 பொருட்களை விட்டுவிட்டீர்கள். பங்கு தீரும் முன் உங்கள் கொள்முதல் முடிக்கவும். | 570.27 |  |  |  |
| `fintech_payment_success` | Your payment of ₹2,500.00 to Chennai Metro was successful. Transaction ID: TXN99812. | சென்னை மெட்ரோவிற்கு நீங்கள் செலுத்திய ₹2, 500.00 வெற்றிகரமாக இருந்தது. பரிவர்த்தனை ஐடிஃ TXN99812. | 556.57 |  |  |  |
| `fintech_payment_failed` | Your payment of ₹750 failed due to insufficient balance. Any debited amount will be refunded within 3 business days. | போதுமான இருப்பு இல்லாததால் நீங்கள் செலுத்திய ₹750 செலுத்தத் தவறிவிட்டது. எந்தவொரு டெபிட் தொகையும் 3 வணிக நாட்களுக்குள் திருப்பித் தரப்படும். | 591.35 |  |  |  |
| `fintech_refund_processed` | A refund of ₹1,200 for order #ORD-5520 has been credited to your bank account. | #ORD-5520 ஆர்டர் செய்ததற்கு ₹1,200 உங்கள் வங்கிக் கணக்கில் வரவு வைக்கப்பட்டுள்ளது. | 425.51 |  |  |  |
| `fintech_bill_due` | Reminder: Your electricity bill of ₹1,840 is due on Dec 30. Pay now to avoid late fees. | நினைவூட்டுங்கள்ஃ டிசம்பர் 30ஆம் தேதி உங்கள் மின்சார கட்டணமான 1,840 ரூபாய் செலுத்த வேண்டும். தாமதக் கட்டணத்தைத் தவிர்க்க இப்போது பணம் செலுத்துங்கள். | 628.56 |  |  |  |
| `fintech_low_balance` | Alert: Your account balance ending in 4321 is below ₹1,000. | எச்சரிக்கைஃ 4321 இல் முடிவடையும் உங்கள் கணக்கு இருப்பு ₹1,000 க்கும் குறைவாக உள்ளது. | 374.35 |  |  |  |
| `health_appointment_confirmed` | Your appointment with Dr. Sundar is confirmed for Dec 27 at 10:30 AM. | டாக்டர் சுந்தருடனான உங்கள் சந்திப்பு டிசம்பர் 27 ஆம் தேதி காலை 10:30 மணிக்கு உறுதிப்படுத்தப்படுகிறது. | 389.51 |  |  |  |
| `health_lab_report` | Hello Lakshmi, your lab report is ready to download from the patient portal. | வணக்கம் லட்சுமி, உங்கள் ஆய்வக அறிக்கை நோயாளி போர்ட்டலில் இருந்து பதிவிறக்கம் செய்ய தயாராக உள்ளது. | 442.47 |  |  |  |
| `edu_assignment_due` | Reminder: Submit your Python Programming assignment before 8:00 PM today. | நினைவூட்டுங்கள்ஃ உங்கள் பைதான் நிரலாக்க வேலையை இன்று இரவு 8 மணிக்கு முன் சமர்ப்பிக்கவும். | 408.27 |  |  |  |
| `edu_exam_results` | Your Semester 4 results have been published. Log in to view your scorecard. | உங்கள் செமஸ்டர் 4 முடிவுகள் வெளியிடப்பட்டுள்ளன. உங்கள் மதிப்பெண் அட்டையைக் காண உள்நுழையவும். | 390.1 |  |  |  |
| `sys_maintenance` | Scheduled maintenance will take place on Sunday from 2:00 AM to 4:00 AM. Services may be temporarily unavailable. | திட்டமிடப்பட்ட பராமரிப்பு ஞாயிற்றுக்கிழமை அதிகாலை 2 மணி முதல் அதிகாலை 4 மணி வரை நடைபெறும். சேவைகள் தற்காலிகமாக கிடைக்காமல் போகலாம். | 433.55 |  |  |  |
| `sys_subscription_expiring` | Your Pro subscription will expire in 5 days. Renew now to continue uninterrupted service. | உங்கள் புரோ சந்தா 5 நாட்களில் காலாவதியாகும். தடையின்றி சேவையைத் தொடர இப்போது புதுப்பிக்கவும். | 414.33 |  |  |  |
