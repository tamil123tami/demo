# Module 1 Sentinel Survival Experiment (10 Sentences)

## Survival Rates (All placeholders in sentence preserved unchanged)

| Format | Survived Unchanged (out of 10) |
|---|---|
| `{var_name}` | 0/10 |
| `__VAR_0__` | 1/10 |
| `[[0]]` | 5/10 |
| `<ID1>` | 10/10 |

## Per-Sentence Details

### `auth_otp`: `Your verification code is {otp}. It is valid for {minutes} minutes. Do not share it with anyone.`
- **`{var_name}` [FAIL]** `Your verification code is {otp}. It is valid for {minutes} minutes. Do not share it with anyone.` -> `உங்கள் சரிபார்ப்பு குறியீடு {ஓடிபி} ஆகும். இது {நிமிடங்கள்} நிமிடங்களுக்கு செல்லுபடியாகும். அதை யாருடனும் பகிர்ந்து கொள்ள வேண்டாம்.`
- **`__VAR_0__` [FAIL]** `Your verification code is __VAR_0__. It is valid for __VAR_1__ minutes. Do not share it with anyone.` -> `உங்கள் சரிபார்ப்பு குறியீடு _ _ VAR _ 0 _ _ ஆகும். இது _ _ VAR _ 1 நிமிடங்களுக்கு செல்லுபடியாகும். அதை யாருடனும் பகிர்ந்து கொள்ள வேண்டாம்.`
- **`[[0]]` [PASS]** `Your verification code is [[0]]. It is valid for [[1]] minutes. Do not share it with anyone.` -> `உங்கள் சரிபார்ப்பு குறியீடு [[0]]. இது [[1]] நிமிடங்களுக்கு செல்லுபடியாகும். அதை யாருடனும் பகிர்ந்து கொள்ள வேண்டாம்.`
- **`<ID1>` [PASS]** `Your verification code is <ID1>. It is valid for <ID2> minutes. Do not share it with anyone.` -> `உங்கள் சரிபார்ப்பு குறியீடு <ID1> ஆகும். இது <ID2> நிமிடங்களுக்கு செல்லுபடியாகும். அதை யாருடனும் பகிர்ந்து கொள்ள வேண்டாம்.`

### `auth_login_alert`: `New login detected on your account from {device} in {location}. If this was not you, reset your password immediately.`
- **`{var_name}` [FAIL]** `New login detected on your account from {device} in {location}. If this was not you, reset your password immediately.` -> `உங்கள் கணக்கில் {சாதனம்} இலிருந்து {இருப்பிடம்} இல் புதிய உள்நுழைவு கண்டறியப்பட்டது. இது நீங்கள் இல்லையென்றால், உங்கள் கடவுச்சொல்லை உடனடியாக மீட்டமைக்கவும்.`
- **`__VAR_0__` [FAIL]** `New login detected on your account from __VAR_0__ in __VAR_1__. If this was not you, reset your password immediately.` -> `உங்கள் கணக்கில் புதிய உள்நுழைவு _ _ VAR _ 0 _ _ in _ _ VAR _ 1 _ _ இலிருந்து கண்டறியப்பட்டது. இது நீங்கள் இல்லையென்றால், உங்கள் கடவுச்சொல்லை உடனடியாக மீட்டமைக்கவும்.`
- **`[[0]]` [FAIL]** `New login detected on your account from [[0]] in [[1]]. If this was not you, reset your password immediately.` -> `[[1] இல் உள்ள [[0]] இலிருந்து உங்கள் கணக்கில் புதிய உள்நுழைவு கண்டறியப்பட்டது. இது நீங்கள் இல்லையென்றால், உங்கள் கடவுச்சொல்லை உடனடியாக மீட்டமைக்கவும்.`
- **`<ID1>` [PASS]** `New login detected on your account from <ID1> in <ID2>. If this was not you, reset your password immediately.` -> `<ID2> இல் உள்ள <ID1> இலிருந்து உங்கள் கணக்கில் புதிய உள்நுழைவு கண்டறியப்பட்டது. இது நீங்கள் இல்லையென்றால், உங்கள் கடவுச்சொல்லை உடனடியாக மீட்டமைக்கவும்.`

### `auth_password_reset`: `Hi {user_name}, your password has been changed successfully.`
- **`{var_name}` [FAIL]** `Hi {user_name}, your password has been changed successfully.` -> `வணக்கம், உங்கள் கடவுச்சொல் வெற்றிகரமாக மாற்றப்பட்டுள்ளது.`
- **`__VAR_0__` [FAIL]** `Hi __VAR_0__, your password has been changed successfully.` -> `வணக்கம் _ _ VAR _ 0 _, உங்கள் கடவுச்சொல் வெற்றிகரமாக மாற்றப்பட்டுள்ளது.`
- **`[[0]]` [PASS]** `Hi [[0]], your password has been changed successfully.` -> `வணக்கம் [[0]], உங்கள் கடவுச்சொல் வெற்றிகரமாக மாற்றப்பட்டுள்ளது.`
- **`<ID1>` [PASS]** `Hi <ID1>, your password has been changed successfully.` -> `வணக்கம் <ID1>, உங்கள் கடவுச்சொல் வெற்றிகரமாக மாற்றப்பட்டுள்ளது.`

### `auth_welcome`: `Welcome to {app_name}, {user_name}! Your account is now verified and ready to use.`
- **`{var_name}` [FAIL]** `Welcome to {app_name}, {user_name}! Your account is now verified and ready to use.` -> `{பயன்பாட்டு _ பெயர்}, {பயனர் _ பெயர்} க்கு வரவேற்கிறோம்! உங்கள் கணக்கு இப்போது சரிபார்க்கப்பட்டு பயன்படுத்த தயாராக உள்ளது.`
- **`__VAR_0__` [FAIL]** `Welcome to __VAR_0__, __VAR_1__! Your account is now verified and ready to use.` -> `உங்கள் கணக்கு இப்போது சரிபார்க்கப்பட்டு பயன்படுத்தத் தயாராக உள்ளது.`
- **`[[0]]` [PASS]** `Welcome to [[0]], [[1]]! Your account is now verified and ready to use.` -> `[[0]], [[1]] க்கு வரவேற்கிறேன்! உங்கள் கணக்கு இப்போது சரிபார்க்கப்பட்டு பயன்படுத்த தயாராக உள்ளது.`
- **`<ID1>` [PASS]** `Welcome to <ID1>, <ID2>! Your account is now verified and ready to use.` -> `<ID1>, <ID2> க்கு வரவேற்கிறேன்! உங்கள் கணக்கு இப்போது சரிபார்க்கப்பட்டு பயன்படுத்த தயாராக உள்ளது.`

### `ecom_order_placed`: `Thank you {user_name}! Your order #{order_id} has been placed successfully.`
- **`{var_name}` [FAIL]** `Thank you {user_name}! Your order #{order_id} has been placed successfully.` -> `நன்றி {பயனர் _ பெயர்}! உங்கள் ஆர்டர் #{ஆர்டர் _ ஐடி} வெற்றிகரமாக வைக்கப்பட்டுள்ளது.`
- **`__VAR_0__` [FAIL]** `Thank you __VAR_0__! Your order #__VAR_1__ has been placed successfully.` -> `நன்றி _ _ VAR _ 0 _! உங்கள் ஆர்டர் #__VAR_1__ வெற்றிகரமாக வைக்கப்பட்டுள்ளது.`
- **`[[0]]` [FAIL]** `Thank you [[0]]! Your order #[[1]] has been placed successfully.` -> `நன்றி [[0]]! உங்கள் ஆர்டர் #[[1] வெற்றிகரமாக வைக்கப்பட்டுள்ளது.`
- **`<ID1>` [PASS]** `Thank you <ID1>! Your order #<ID2> has been placed successfully.` -> `நன்றி <ID1>! உங்கள் ஆர்டர் #<ID2> வெற்றிகரமாக வைக்கப்பட்டுள்ளது.`

### `ecom_order_shipped`: `Hello {user_name}, your order #{order_id} worth ₹{amount} has been shipped. Expected delivery: {delivery_date}.`
- **`{var_name}` [FAIL]** `Hello {user_name}, your order #{order_id} worth ₹{amount} has been shipped. Expected delivery: {delivery_date}.` -> `வணக்கம் {பயனர் _ பெயர்}, உங்கள் ஆர்டர் #{ஆர்டர் _ ஐடி} மதிப்பு ₹ {தொகை} அனுப்பப்பட்டுள்ளது. எதிர்பார்க்கப்பட்ட டெலிவரிஃ {டெலிவரி _ தேதி}.`
- **`__VAR_0__` [FAIL]** `Hello __VAR_0__, your order #__VAR_1__ worth ₹__VAR_2__ has been shipped. Expected delivery: __VAR_3__.` -> `வணக்கம் _ _ VAR _ 0 _, உங்கள் ஆர்டர் ₹ _ _ VAR _ 2 _ _ மதிப்புள்ள #__VAR_1__ அனுப்பப்பட்டுள்ளது. எதிர்பார்க்கப்படும் டெலிவரிஃ _ _ VAR _ 3 _.`
- **`[[0]]` [FAIL]** `Hello [[0]], your order #[[1]] worth ₹[[2]] has been shipped. Expected delivery: [[3]].` -> `வணக்கம் [[0]], உங்கள் ஆர்டர் #[[1] மதிப்பு ₹ [[2] அனுப்பப்பட்டுள்ளது. எதிர்பார்க்கப்பட்ட டெலிவரிஃ [[3]].`
- **`<ID1>` [PASS]** `Hello <ID1>, your order #<ID2> worth ₹<ID3> has been shipped. Expected delivery: <ID4>.` -> `வணக்கம் <ID1>, உங்கள் ஆர்டர் #<ID2> மதிப்பு ₹ <ID3> அனுப்பப்பட்டுள்ளது. எதிர்பார்க்கப்பட்ட டெலிவரிஃ <ID4>.`

### `ecom_out_for_delivery`: `Your order #{order_id} is out for delivery today. Share delivery PIN {pin} with the agent.`
- **`{var_name}` [FAIL]** `Your order #{order_id} is out for delivery today. Share delivery PIN {pin} with the agent.` -> `உங்கள் ஆர்டர் #{ஆர்டர் _ ஐடி} இன்று டெலிவரிக்கு வெளியே உள்ளது. டெலிவரி பின் {பின்} முகவருடன் பகிர்ந்து கொள்ளுங்கள்.`
- **`__VAR_0__` [FAIL]** `Your order #__VAR_0__ is out for delivery today. Share delivery PIN __VAR_1__ with the agent.` -> `உங்கள் ஆர்டர் #__VAR_0__ இன்று டெலிவரிக்கு வெளியே உள்ளது. டெலிவரி பின் _ _ VAR _ 1 _ _ ஐ முகவருடன் பகிர்ந்து கொள்ளுங்கள்.`
- **`[[0]]` [FAIL]** `Your order #[[0]] is out for delivery today. Share delivery PIN [[1]] with the agent.` -> `உங்கள் ஆர்டர் #[[0]] இன்று டெலிவரி செய்யப்படுகிறது. டெலிவரி பின் எண்ணை [[1] முகவருடன் பகிர்ந்து கொள்ளுங்கள்.`
- **`<ID1>` [PASS]** `Your order #<ID1> is out for delivery today. Share delivery PIN <ID2> with the agent.` -> `உங்கள் ஆர்டர் #<ID1> இன்று டெலிவரிக்கு வெளியே உள்ளது. டெலிவரி பின் <ID2> முகவருடன் பகிர்ந்து கொள்ளுங்கள்.`

### `ecom_order_delivered`: `Your order #{order_id} has been delivered. Thank you for shopping with us!`
- **`{var_name}` [FAIL]** `Your order #{order_id} has been delivered. Thank you for shopping with us!` -> `உங்கள் ஆர்டர் #{ஆர்டர் _ ஐடி} டெலிவரி செய்யப்பட்டுள்ளது. எங்களுடன் ஷாப்பிங் செய்ததற்கு நன்றி!`
- **`__VAR_0__` [PASS]** `Your order #__VAR_0__ has been delivered. Thank you for shopping with us!` -> `உங்கள் ஆர்டர் #__VAR_0__ டெலிவரி செய்யப்பட்டுள்ளது. எங்களுடன் ஷாப்பிங் செய்ததற்கு நன்றி!`
- **`[[0]]` [PASS]** `Your order #[[0]] has been delivered. Thank you for shopping with us!` -> `உங்கள் ஆர்டர் #[[0]] டெலிவரி செய்யப்பட்டுள்ளது. எங்களுடன் ஷாப்பிங் செய்ததற்கு நன்றி!`
- **`<ID1>` [PASS]** `Your order #<ID1> has been delivered. Thank you for shopping with us!` -> `உங்கள் ஆர்டர் #<ID1> டெலிவரி செய்யப்பட்டுள்ளது. எங்களுடன் ஷாப்பிங் செய்ததற்கு நன்றி!`

### `ecom_cart_reminder`: `Hi {user_name}, you left {item_count} items in your cart. Complete your purchase before stock runs out.`
- **`{var_name}` [FAIL]** `Hi {user_name}, you left {item_count} items in your cart. Complete your purchase before stock runs out.` -> `வணக்கம் {பயனர் _ பெயர்}, நீங்கள் உங்கள் கார்ட்டில் {உருப்படி _ எண்ணிக்கை} உருப்படிகளை விட்டுவிட்டீர்கள். பங்கு தீர்ந்துபோகும் முன் உங்கள் கொள்முதல் முடிக்கவும்.`
- **`__VAR_0__` [FAIL]** `Hi __VAR_0__, you left __VAR_1__ items in your cart. Complete your purchase before stock runs out.` -> `வணக்கம் _ _ VAR _ 0 _, நீங்கள் உங்கள் வண்டியில் _ _ VAR _ 1 _ _ பொருட்களை விட்டு விட்டீர்கள். பங்கு முடிவதற்கு முன்பு உங்கள் கொள்முதல் முடிக்கவும்.`
- **`[[0]]` [PASS]** `Hi [[0]], you left [[1]] items in your cart. Complete your purchase before stock runs out.` -> `வணக்கம் [[0]], நீங்கள் [[1]] பொருட்களை உங்கள் வண்டியில் விட்டுவிட்டீர்கள். பங்கு தீரும் முன் உங்கள் கொள்முதல் முடிக்கவும்.`
- **`<ID1>` [PASS]** `Hi <ID1>, you left <ID2> items in your cart. Complete your purchase before stock runs out.` -> `வணக்கம் <ID1>, நீங்கள் உங்கள் கார்ட்டில் <ID2> உருப்படிகளை விட்டுவிட்டீர்கள். பங்கு தீரும் முன் உங்கள் கொள்முதல் முடிக்கவும்.`

### `fintech_payment_success`: `Your payment of ₹{amount} to {merchant} was successful. Transaction ID: {transaction_id}.`
- **`{var_name}` [FAIL]** `Your payment of ₹{amount} to {merchant} was successful. Transaction ID: {transaction_id}.` -> `{வணிகர்} க்கு நீங்கள் செலுத்திய ₹ {தொகை} வெற்றிகரமாக இருந்தது. பரிவர்த்தனை ஐடிஃ {பரிவர்த்தனை _ ஐடி}.`
- **`__VAR_0__` [FAIL]** `Your payment of ₹__VAR_0__ to __VAR_1__ was successful. Transaction ID: __VAR_2__.` -> `நீங்கள் செலுத்திய ₹ _ _ VAR _ 0 _ _ முதல் _ _ VAR _ 1 _ _ வெற்றிகரமாக இருந்தது. பரிவர்த்தனை ஐடிஃ _ _ VAR _ 2 _.`
- **`[[0]]` [FAIL]** `Your payment of ₹[[0]] to [[1]] was successful. Transaction ID: [[2]].` -> `[[1] க்கு நீங்கள் செலுத்திய ₹ [[0]] பணம் வெற்றிகரமாக இருந்தது. பரிவர்த்தனை ஐடிஃ [[2]].`
- **`<ID1>` [PASS]** `Your payment of ₹<ID1> to <ID2> was successful. Transaction ID: <ID3>.` -> `நீங்கள் செலுத்திய ₹ <ID1> முதல் <ID2> பணம் வெற்றிகரமாக இருந்தது. பரிவர்த்தனை ஐடிஃ <ID3>.`
