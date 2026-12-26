# Module 2 Comparison — Opaque (`<ID901>`) vs Type-Hinted (`merchant <ID901>`, `app <ID901>`) on 1B

## Summary (10 Templates)

| Strategy | Token Survived | Sentence Correct | Notes |
|---|---:|---:|---|
| Opaque (`<ID901>`) | 10/10 | 4/10 | High tag reliability; `1B` fixes `to {merchant}` direction, but `auth_welcome` attaches `-க்கு` to `{user_name}` |
| Minimal Type-Hinted (`app <ID901>`, `merchant <ID901>`) | 10/10 | 6/10 | Fixes `auth_welcome` role and `fintech_payment_success` phrasing; keeps extra hint noun (`பயன்பாட்டிற்கு`, `வணிகர்`) |

## Per-Sentence Breakdown

| ID | Opaque Token OK | Opaque Sentence OK | Hinted Token OK | Hinted Sentence OK | Opaque Output | Hinted Output | Notes |
|---|---|---|---|---|---|---|---|
| `auth_otp` | YES | YES | YES | YES | உங்கள் சரிபார்ப்பு குறியீடு {otp}. இது {minutes} நிமிடங்களுக்கு செல்லுபடியாகும். அதை யாருடனும் பகிர்ந்து கொள்ள வேண்டாம். | உங்கள் சரிபார்ப்பு குறியீடு {otp}. இது {minutes} நிமிடங்களுக்கு செல்லுபடியாகும். அதை யாருடனும் பகிர்ந்து கொள்ள வேண்டாம். | Clean in both |
| `auth_login_alert` | YES | YES | YES | YES | {location} இல் உள்ள {device} இலிருந்து உங்கள் கணக்கில் புதிய உள்நுழைவு கண்டறியப்பட்டது. இது நீங்கள் இல்லையென்றால், உங்கள் கடவுச்சொல்லை உடனடியாக மீட்டமைக்கவும். | {location} இல் உள்ள {device} இலிருந்து உங்கள் கணக்கில் புதிய உள்நுழைவு கண்டறியப்பட்டது. இது நீங்கள் இல்லையென்றால், உங்கள் கடவுச்சொல்லை உடனடியாக மீட்டமைக்கவும். | Clean SOV reordering in both |
| `auth_password_reset` | YES | YES | YES | YES | வணக்கம் {user_name}, உங்கள் கடவுச்சொல் வெற்றிகரமாக மாற்றப்பட்டுள்ளது. | வணக்கம் {user_name}, உங்கள் கடவுச்சொல் வெற்றிகரமாக மாற்றப்பட்டுள்ளது. | Clean in both |
| `auth_welcome` | YES | NO | YES | YES | {app_name}, {user_name} க்கு வரவேற்கிறோம்! உங்கள் கணக்கு இப்போது சரிபார்க்கப்பட்டு பயன்படுத்த தயாராக உள்ளது. | பயன்பாட்டிற்கு வரவேற்கிறோம் {app_name}, {user_name}! உங்கள் கணக்கு இப்போது சரிபார்க்கப்பட்டு பயன்படுத்த தயாராக உள்ளது. | Opaque attaches `-க்கு` to `{user_name}` (`{app_name}, {user_name} க்கு`); Hinted fixes destination (`பயன்பாட்டிற்கு வரவேற்கிறோம் {app_name}, {user_name}!`) |
| `ecom_order_placed` | YES | NO | YES | NO | நன்றி {user_name}! உங்கள் ஆர்டர் #{order_id} வெற்றிகரமாக வைக்கப்பட்டுள்ளது. | நன்றி {user_name}! உங்கள் ஆர்டர் #{order_id} வெற்றிகரமாக வைக்கப்பட்டுள்ளது. | `வைக்கப்பட்டுள்ளது` unnatural for order placed |
| `ecom_order_shipped` | YES | NO | YES | NO | வணக்கம் {user_name}, உங்கள் ஆர்டர் #{order_id} மதிப்பு ₹ {amount} அனுப்பப்பட்டுள்ளது. எதிர்பார்க்கப்பட்ட டெலிவரி: {delivery_date}. | வணக்கம் {user_name}, உங்கள் ஆர்டர் #{order_id} மதிப்பு ₹ {amount} அனுப்பப்பட்டுள்ளது. எதிர்பார்க்கப்பட்ட டெலிவரி: {delivery_date}. | `மதிப்பு ₹ {amount}` awkward (`மதிப்புள்ள` missing) + space after `₹` |
| `ecom_out_for_delivery` | YES | NO | YES | NO | உங்கள் ஆர்டர் #{order_id} இன்று டெலிவரிக்கு வெளியே உள்ளது. டெலிவரி பின் {pin} ஐ முகவருடன் பகிர்ந்து கொள்ளுங்கள். | உங்கள் ஆர்டர் #{order_id} இன்று டெலிவரிக்கு வெளியே உள்ளது. டெலிவரி பின் {pin} ஐ முகவருடன் பகிர்ந்து கொள்ளுங்கள். | Literal `டெலிவரிக்கு வெளியே உள்ளது` |
| `ecom_order_delivered` | YES | YES | YES | YES | உங்கள் ஆர்டர் #{order_id} டெலிவரி செய்யப்பட்டுள்ளது. எங்களுடன் ஷாப்பிங் செய்ததற்கு நன்றி! | உங்கள் ஆர்டர் #{order_id} டெலிவரி செய்யப்பட்டுள்ளது. எங்களுடன் ஷாப்பிங் செய்ததற்கு நன்றி! | Clean in both |
| `ecom_cart_reminder` | YES | NO | YES | NO | வணக்கம் {user_name}, நீங்கள் உங்கள் கார்ட்டில் {item_count} உருப்படிகளை விட்டு விட்டீர்கள். பங்கு முடிவதற்கு முன்பு உங்கள் வாங்குதலை முடிக்கவும். | வணக்கம் {user_name}, நீங்கள் உங்கள் கார்ட்டில் {item_count} உருப்படிகளை விட்டு விட்டீர்கள். பங்கு முடிவதற்கு முன்பு உங்கள் வாங்குதலை முடிக்கவும். | Literal `உருப்படிகளை` + `பங்கு` instead of `கையிருப்பு` |
| `fintech_payment_success` | YES | NO | YES | YES | நீங்கள் செலுத்திய ₹ {amount} ஐ {merchant} க்கு செலுத்தியது வெற்றிகரமாக இருந்தது. பரிவர்த்தனை ஐடி: {transaction_id}. | வணிகர் {merchant} க்கு நீங்கள் செலுத்திய ₹ {amount} பணம் வெற்றிகரமாக செலுத்தப்பட்டது. பரிவர்த்தனை ஐடி: {transaction_id}. | Both preserve direction (`{merchant} க்கு`); Opaque repeats `செலுத்திய ... செலுத்தியது`; Hinted reads cleanly (`வணிகர் {merchant} க்கு ... செலுத்தப்பட்டது`) |
