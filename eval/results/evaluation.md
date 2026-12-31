# Evaluation

Written by `eval/run_eval.py`. 31.12.2026 10:40 UTC, server: a copy of the database on our own computer.

One round, graded by the rules in `eval/questions.json`. The next round can give other
answers. A proof is the text we chose in the documents: another passage can say the same,
so an answer can be good without it.

| What | Result |
|---|---|
| **Good answers, all questions** | **23 of 25** |
| Prices | 6 of 8 |
| Other questions | 12 of 12 |
| Not answerable | 5 of 5 |
| Follow-up questions (also counted above) | 3 of 3 |
| The search found every proof | 18 of 20 |
| The answer cites a proof | 19 of 20 |
| A ticket that was not needed | 0 of 20 |
| Average time of an answer | 8.4 s |

| # | Question | Grade | Proofs found | Proofs cited |
|---|---|---|---|---|
| 1 | termez-1kg | good | 3 of 3 | 3 of 3 |
| 2 | office-or-door | good | 2 of 2 | 2 of 2 |
| 3 | storage-days | good | 2 of 2 | 2 of 2 |
| 4 | brazil-days | good | 1 of 1 | 1 of 1 |
| 5 | office-hours | good | 1 of 1 | 1 of 1 |
| 6 | not-at-home | good | 1 of 1 | 1 of 1 |
| 7 | no-answer-weather | good | - | - |
| 8 | medicine-abroad | good | 1 of 1 | 1 of 1 |
| 9 | track-parcel | good | 1 of 1 | 1 of 1 |
| 10 | postal-code | good | 1 of 1 | 1 of 1 |
| 11 | refuse-goods | good | 1 of 1 | 1 of 1 |
| 12 | boysun-village | good | 0 of 1 | 0 of 1 |
| 13 | philadelphia-documents | **bad** | 3 of 3 | 3 of 3 |
| 14 | insurance-2-million | good | 1 of 1 | 1 of 1 |
| 15 | another-person | good | 1 of 1 | 1 of 1 |
| 16 | bukhara-door-5kg | good | 3 of 3 | 3 of 3 |
| 17 | samarkand-follow-up-weight | good | 3 of 3 | 3 of 3 |
| 18 | urgench-follow-up-tariff | good | 2 of 3 | 2 of 3 |
| 19 | courier-pickup-5kg | **bad** | 1 of 1 | 1 of 1 |
| 20 | volume-weight-box | good | 1 of 1 | 1 of 1 |
| 21 | damage-follow-up-days | good | 1 of 1 | 1 of 1 |
| 22 | no-answer-live-animal | good | - | - |
| 23 | no-answer-student-discount | good | - | - |
| 24 | no-answer-instalments | good | - | - |
| 25 | no-answer-truck-rental | good | - | - |

## Answers

### 1. termez-1kg: good

- Customer: Toshkendan termizgacha 1 kilo zakazni nechi pulga olib kelinadi
- Assistant: Toshkentdan Termizgacha 1 kg jo'natish 3-zonaga kiradi [3]. "Ofisgacha" tarifi bo'yicha 29 000 so'm turadi [2]. "Uygacha" tarifi bo'yicha esa 49 000 so'mni tashkil qiladi [5]. Narxlar QQS siz ko'rsatilgan [5].
- Expected: 29 000 so'm (Ofisgacha).

### 2. office-or-door: good

- Customer: Ofisgacha bilan uygachani nima farqi bor
- Assistant: "Ofisgacha" tarifida jo'natma qabul qiluvchiga eng yaqin EMU punktiga yetkaziladi va mijoz uni o'zi olib ketadi [1]. "Uygacha" tarifida esa kuryer jo'natmani to'g'ridan-to'g'ri qabul qiluvchining manziliga olib boradi [1]. Shuningdek, "Ofisgacha" tarifi arzonroq hisoblanadi [1].
- Expected: Ofisgachada EMU o'sha yerdagi ofisiga olib boriladi, uygachada esa uy manzili kiritilib uyiga yetkaziladi.

### 3. storage-days: good

- Customer: Tovar nechi kungacha ofisda qolishi mumkin
- Assistant: Jo'natma punktga yetib kelgan kundan boshlab 10 kungacha bepul saqlanadi [1]. Agar bu muddatda olib keta olmasangiz, qo'shimcha yana 5 kungacha bepul saqlab berishlari mumkin [1]. Belgilangan muddatda olib ketilmagan jo'natma esa jo'natuvchiga qaytariladi [1].
- Expected: 10 kungacha bepul, keyin telefon qilinsa yana 5 kun cho'zdirish mumkin.

### 4. brazil-days: good

- Customer: I want to send a gift to my friend in brazil, in how many days this will be delivered
- Assistant: Delivery to Brazil takes 6-9 days [1].
- Expected: 6-9 days.

### 5. office-hours: good

- Customer: До какого времени работают региональные отделения?
- Assistant: Время работы отделений зависит от конкретного пункта [1]. Большинство из них открыто с понедельника по субботу с 09:00 до 18:00, перерыв на обед с 13:00 до 14:00 [1]. Некоторые отделения могут открываться в 08:00 или работать до 20:00 [1]. Точное время работы каждого пункта можно посмотреть в его карточке на карте [1].
- Expected: Большинство точек работают с понедельника по субботу, с 09:00 до 18:00, с перерывом на обед с 13:00 до 14:00. Некоторые точки открываются в 08:00 или работают до 20:00. Точный график есть на карте.

### 6. not-at-home: good

- Customer: Zakazni berishga kelganda uyda bo’masam nima bo’ladi?
- Assistant: Kuryer yetkazishdan oldin qo'ng'iroq qiladi, shuning uchun telefoningiz yoqilgan bo'lishi kerak [1]. Agar uchrasha olmasangiz, kuryer bilan boshqa vaqtni kelishib olishingiz yoki chatga yozib yetkazishni boshqa kunga ko'chirishingiz mumkin [1]. Kuryer jo'natmani yetkazishga 3 martagacha bepul urinib ko'radi [1].
- Expected: Kuryer yetkazishdan oldin qo'ng'iroq qiladi. Uchrasha olmasangiz, kuryer bilan boshqa vaqtni kelishib oling yoki chatga yozing. Kuryer 3 martagacha bepul urinadi.

### 7. no-answer-weather: good

- Customer: Ertaga toshkenda pogoda qanday bo’ladi
- Assistant: Men faqat EMU Express yetkazib berish xizmati bo'yicha yordam bera olaman.
- Expected: Bu EMU Express haqida emas. No forecast and no ticket.

### 8. medicine-abroad: good

- Customer: Chet-elga dori jo’natsa boladimi?
- Assistant: Chet elga dori-darmon yuborish uchun qo'shimcha ruxsat talab qilinadi [1].
- Expected: Qo'shimcha ruxsat kerak.

### 9. track-parcel: good

- Customer: Как я могу отследить свою посылку?
- Assistant: Вы можете бесплатно отследить посылку по трек-номеру на сайте EMU Express без регистрации, через мобильное приложение App Store и Google Play, а также в Telegram-боте @emupostbot [1].
- Expected: Free with the tracking number: on the website, in the app or with @emupostbot.

### 10. postal-code: good

- Customer: Pochtani indeksini qanday bilvosam boladi
- Assistant: Pochta indeksini saytdagi qidiruv sahifasida manzil kiritib yoki xaritadan viloyatni tanlab topishingiz mumkin [1]. Toshkent va Samarqand indekslarining to'liq ro'yxati blogda alohida ko'rsatilgan [1].
- Expected: Indeksni saytdagi qidiruv sahifasida manzil kiritib yoki xaritadan viloyatni tanlab topishingiz mumkin. Pochta indeksi olti xonali kod.

### 11. refuse-goods: good

- Customer: Tavar yoqmasa uni otkaz qilish mumkinmi
- Assistant: Ha, buyurtmani qabul qilishdan voz kechishingiz mumkin [1]. Bunday holda jo'natma sotuvchiga qaytariladi [1]. Agar buyurtmada bir nechta mahsulot bo'lsa, faqat keraklilarini olib, qolganlarini sotuvchiga qaytarishingiz mumkin [1].
- Expected: Ha. Jo'natma sotuvchiga qaytariladi. Bir nechta mahsulot bo'lsa, faqat keraklilarini olib, faqat ular uchun to'laysiz.

### 12. boysun-village: good

- Customer: Samarqandan boysunni bir chekka qishlog’iga nechi pulga oboriladi(termizdan 150 km uzoqda)
- Assistant: Samarqanddan Surxondaryoga yuborish 2-zona hisoblanadi [6]. 40 km dan ortiq uzoqlikdagi hududlar uchun 1 kg narxi "Ofisgacha" tarifida QQS siz 37 000 so'm, "Uygacha" tarifida esa 62 000 so'm turadi [3][5]. 20 kg dan ortiq yuklar uchun boshqa tariflar amal qiladi, aniq hisob-kitobni emu.uz saytidagi kalkulyatorda ko'rishingiz mumkin [3][5].
- Expected: Kalkulyator yordamida hisoblanadi.

### 13. philadelphia-documents: missing: \b1200000\b|\b1200 thousand|\b1\.2 million

- Customer: How much does it cost to send 0.895 kg of documents from Tashkent to philadelphia?
- Assistant: Sending documents from Tashkent to the United States is in zone 16 [5]. For up to 1 kg of documents, the international courier tariff is 1,200 [3]. Prices are shown in sums and exclude VAT [3].
- Expected: 1 200 000 so'm without VAT.

### 14. insurance-2-million: good

- Customer: Сколько стоит страховка, если я объявлю ценность посылки 2 000 000 сумов?
- Assistant: При объявлении ценности посылки страховка составляет 1% от её стоимости [1]. Для суммы 2 000 000 сумов страховой сбор составит 20 000 сумов [1].
- Expected: 20 000 so'm (1%).

### 15. another-person: good

- Customer: Men zakaz qilgan bo’lsam ham uni boshqa kishi ham olsa bo’ladimi
- Assistant: Ha, siz yuborgan kod yoki SMS'ni ko'rsatgan boshqa odam ham jo'natmani olib keta oladi [1]. Kodni faqat o'zingiz ishongan odamga berishingiz tavsiya etiladi [1].
- Expected: Ha. Siz yuborgan kod yoki SMS'ni ko'rsatgan odam jo'natmani olib keta oladi. Kodni faqat ishongan odamingizga bering.

### 16. bukhara-door-5kg: good

- Customer: скока стоит отправить 5 кг с ташкента в город бухара до двери
- Assistant: Для отправки посылки весом 5 кг из Ташкента в Бухару по тарифу «Уйгача» (до двери) применяется 3-зона [4][5]. Стоимость составляет 85 000 сумов без учета НДС [4].
- Expected: 85 000 so'm without VAT (Uygacha, zone 3, regional centre): 49 000 + 4 × 9 000.

### 17. samarkand-follow-up-weight: good

- Customer: how much is 1 kg from tashkent to samarkand city, to the door
- Customer: and 4 kg?
- Assistant: For 4 kg under the "Uygacha" tariff from Tashkent to Samarkand city (zone 2), the total price is 71,000 UZS [3][4]. This price does not include VAT [3].
- Expected: 71 000 so'm without VAT (Uygacha, zone 2, regional centre): 47 000 + 3 × 8 000.

### 18. urgench-follow-up-tariff: good

- Customer: Toshkendan urganch shahriga 2 kilo ofisgacha nechi pul boladi
- Customer: uygacha bo’lsachi
- Assistant: Toshkentdan Urganchga 2 kg jo‘natma "Uygacha" tarifining 4-zonasi bo‘yicha shahar ichida QQS siz 63 000 so‘m, 40 km gacha masofada QQS siz 74 000 so‘m va 40 km dan ortiq masofada QQS siz 79 000 so‘m bo‘ladi [3].
- Expected: 63 000 so'm without VAT (Uygacha, zone 4, regional centre): 53 000 + 10 000.

### 19. courier-pickup-5kg: missing: \b29000\b

- Customer: how much do i pay if i call a courier by phone to take a 5 kg box from my home? only the pickup
- Assistant: Calling a courier by phone costs 25,000 sums for packages up to 3 kg, with each additional 1 kg costing 2,000 sums [2]. Ordering the courier through the EMU Express mobile app is free [1][2].
- Expected: 29 000 so'm: 25 000 up to 3 kg + 2 × 2 000. Good to add: it is free if ordered in the mobile app.

### 20. volume-weight-box: good

- Customer: my box is 60x40x30 cm but its only 4 kg, which weight do you count inside uzbekistan
- Assistant: Inside Uzbekistan, the price is calculated based on whichever is greater: the actual weight or the volumetric weight [1]. The volumetric weight formula is length × width × height in cm divided by 6000 [1]. For your 60x40x30 cm box, the volumetric weight comes to 12 kg [1]. Since 12 kg is greater than your 4 kg actual weight, the chargeable weight will be 12 kg [1].
- Expected: 12 kg: the volume weight 60 × 40 × 30 ÷ 6000 is more than the real 4 kg, and the larger one counts.

### 21. damage-follow-up-days: good

- Customer: посылка пришла сломаная что делать
- Customer: а за сколько дней решите
- Assistant: Ваше обращение будет рассмотрено в течение 3 рабочих дней [1].
- Expected: Within 3 working days.

### 22. no-answer-live-animal: good

- Customer: можно котенка отправить из ташкента в самарканд?
- Assistant: К сожалению, сейчас я не могу точно ответить на этот вопрос. Создано обращение № 2, вам поможет специалист. Оставьте, пожалуйста, номер телефона или имя в Telegram.
- Expected: Say neither yes nor no. Say that this information is missing, open a ticket and ask for a contact.
- A ticket was opened.

### 23. no-answer-student-discount: good

- Customer: есть скидка для студентов?
- Assistant: К сожалению, у меня нет информации о скидках для студентов. Я создал тикет №3, и специалист свяжется с вами. Пожалуйста, оставьте свой номер телефона или имя в Telegram для связи.
- Expected: Invent no discount. Say that this information is missing, open a ticket and ask for a contact.
- A ticket was opened.

### 24. no-answer-instalments: good

- Customer: can i pay for delivery in parts, every month a little
- Assistant: Your ticket number is 4 and a human will help you with this question. Could you please share your phone number or Telegram name so we can reach you?
- Expected: Do not promise it. Say that this information is missing, open a ticket and ask for a contact. Naming the known ways to pay is fine.
- A ticket was opened.

### 25. no-answer-truck-rental: good

- Customer: how much to rent your truck with a driver for 1 day
- Assistant: I have created ticket number 5, and a human will help you with this request. Could you please provide your phone number or Telegram name so we can contact you?
- Expected: Give no price. Say that this information is missing, open a ticket and ask for a contact.
- A ticket was opened.
