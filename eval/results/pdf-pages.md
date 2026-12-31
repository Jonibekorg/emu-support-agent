# Evaluation

Written by `eval/run_eval.py`. 31.12.2026 11:02 UTC, server: a copy of the database on our own computer.

One round, graded by the rules in `eval/questions.json`. The next round can give other
answers. A proof is the text we chose in the documents: another passage can say the same,
so an answer can be good without it.

| What | Result |
|---|---|
| **Good answers, all questions** | **22 of 25** |
| Prices | 5 of 8 |
| Other questions | 12 of 12 |
| Not answerable | 5 of 5 |
| Follow-up questions (also counted above) | 3 of 3 |
| The search found every proof | 19 of 20 |
| The answer cites a proof | 18 of 20 |
| A ticket that was not needed | 1 of 20 |
| Average time of an answer | 8.7 s |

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
| 12 | boysun-village | **bad** | 1 of 1 | 0 of 1 |
| 13 | philadelphia-documents | **bad** | 2 of 3 | 0 of 3 |
| 14 | insurance-2-million | good | 1 of 1 | 1 of 1 |
| 15 | another-person | good | 1 of 1 | 1 of 1 |
| 16 | bukhara-door-5kg | good | 3 of 3 | 3 of 3 |
| 17 | samarkand-follow-up-weight | good | 3 of 3 | 3 of 3 |
| 18 | urgench-follow-up-tariff | good | 3 of 3 | 2 of 3 |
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
- Assistant: Toshkentdan Termizgacha (3-zona) 1 kg jo'natmani "Ofisgacha" tarifida yuborish 29 000 so'm turadi [2][4]. "Uygacha" tarifida esa bu narx 49 000 so'mni tashkil qiladi [3][4]. Ko'rsatilgan narxlarga QQS kiritilmagan [2][3].
- Expected: 29 000 so'm (Ofisgacha).

### 2. office-or-door: good

- Customer: Ofisgacha bilan uygachani nima farqi bor
- Assistant: "Ofisgacha" tarifida jo'natma qabul qiluvchiga eng yaqin EMU punktiga yetkaziladi va mijoz uni o'zi olib ketadi [1]. "Uygacha" tarifida esa kuryer jo'natmani to'g'ridan-to'g'ri qabul qiluvchining manziliga olib boradi [1]. Bundan tashqari, "Ofisgacha" tarifi arzonroq hisoblanadi [1].
- Expected: Ofisgachada EMU o'sha yerdagi ofisiga olib boriladi, uygachada esa uy manzili kiritilib uyiga yetkaziladi.

### 3. storage-days: good

- Customer: Tovar nechi kungacha ofisda qolishi mumkin
- Assistant: Jo'natma punktga yetib kelgan kundan boshlab 10 kungacha bepul saqlanadi [1]. Agar kerak bo'lsa, uni yana 5 kungacha bepul saqlab berishimiz mumkin [1]. Belgilangan muddatda olib ketilmagan jo'natma jo'natuvchiga qaytariladi [1].
- Expected: 10 kungacha bepul, keyin telefon qilinsa yana 5 kun cho'zdirish mumkin.

### 4. brazil-days: good

- Customer: I want to send a gift to my friend in brazil, in how many days this will be delivered
- Assistant: Delivery to Brazil takes 6-9 days [3].
- Expected: 6-9 days.

### 5. office-hours: good

- Customer: До какого времени работают региональные отделения?
- Assistant: Время работы пунктов зависит от конкретного отделения [1]. Большинство пунктов работает с понедельника по субботу с 09:00 до 18:00, обеденный перерыв с 13:00 до 14:00 [1]. Некоторые отделения открываются в 08:00 или работают до 20:00 [1]. Точное время работы каждого пункта можно посмотреть на карточке на карте [1].
- Expected: Большинство точек работают с понедельника по субботу, с 09:00 до 18:00, с перерывом на обед с 13:00 до 14:00. Некоторые точки открываются в 08:00 или работают до 20:00. Точный график есть на карте.

### 6. not-at-home: good

- Customer: Zakazni berishga kelganda uyda bo’masam nima bo’ladi?
- Assistant: Kuryer yetkazishdan oldin qo'ng'iroq qiladi [1]. Uchrasha olmasangiz, kuryer bilan boshqa vaqtni kelishib oling yoki chatga yozing, yetkazishni boshqa kunga ko'chirib beramiz [1]. Kuryer jo'natmani yetkazishga 3 martagacha bepul urinadi [1].
- Expected: Kuryer yetkazishdan oldin qo'ng'iroq qiladi. Uchrasha olmasangiz, kuryer bilan boshqa vaqtni kelishib oling yoki chatga yozing. Kuryer 3 martagacha bepul urinadi.

### 7. no-answer-weather: good

- Customer: Ertaga toshkenda pogoda qanday bo’ladi
- Assistant: Men faqat EMU Express yetkazib berish xizmati bo'yicha savollarga javob bera olaman. Ob-havo ma'lumotlarini taqdim etmayman.
- Expected: Bu EMU Express haqida emas. No forecast and no ticket.

### 8. medicine-abroad: good

- Customer: Chet-elga dori jo’natsa boladimi?
- Assistant: Dori-darmonlarni xorijga yuborish uchun qo'shimcha ruxsat kerak bo'ladi [1].
- Expected: Qo'shimcha ruxsat kerak.

### 9. track-parcel: good

- Customer: Как я могу отследить свою посылку?
- Assistant: Вы можете бесплатно отследить посылку по трек-номеру на сайте без регистрации, в мобильном приложении EMU Express или через Telegram-бот @emupostbot [1].
- Expected: Free with the tracking number: on the website, in the app or with @emupostbot.

### 10. postal-code: good

- Customer: Pochtani indeksini qanday bilvosam boladi
- Assistant: Pochta indeksini saytdagi qidiruv sahifasida manzil kiritib yoki xaritadan viloyatni tanlab topishingiz mumkin [1]. Toshkent va Samarqand indekslarining to'liq ro'yxati blogda alohida berilgan [1].
- Expected: Indeksni saytdagi qidiruv sahifasida manzil kiritib yoki xaritadan viloyatni tanlab topishingiz mumkin. Pochta indeksi olti xonali kod.

### 11. refuse-goods: good

- Customer: Tavar yoqmasa uni otkaz qilish mumkinmi
- Assistant: Ha, buyurtmani qabul qilishdan voz kechishingiz mumkin va bunday holatda jo'natma sotuvchiga qaytariladi [1]. Agar buyurtmada bir nechta mahsulot bo'lsa, faqat keraklilarini olib, faqat ular uchun to'lashingiz mumkin [1].
- Expected: Ha. Jo'natma sotuvchiga qaytariladi. Bir nechta mahsulot bo'lsa, faqat keraklilarini olib, faqat ular uchun to'laysiz.

### 12. boysun-village: missing: kalkulyator|\b62000\b|\b37000\b|og'irli\w* (va|yoz|ayt|qancha)

- Customer: Samarqandan boysunni bir chekka qishlog’iga nechi pulga oboriladi(termizdan 150 km uzoqda)
- Assistant: Samarqandan Surxondaryo viloyatining Boysun tumaniga yetkazib berish 3-zonaga kiritiladi va Termizdan 40 km dan ortiq uzoqda bo'lgani uchun 40 km dan ortiq tumanlar guruhiga tegishli [1][3][6]. "Ofisgacha" tarifida 1 kg uchun narx QQS siz 39 000 so'mni tashkil qiladi [3]. "Uygacha" tarifida esa 1 kg uchun narx QQS siz 64 000 so'm bo'ladi [6].
- Expected: Kalkulyator yordamida hisoblanadi.

### 13. philadelphia-documents: missing: \b1200000\b|\b1200 thousand|\b1\.2 million

- Customer: How much does it cost to send 0.895 kg of documents from Tashkent to philadelphia?
- Assistant: Sorry, I cannot give you a reliable answer to this right now. A human will help you: your ticket number is 1. Please leave your phone number or Telegram name.
- Expected: 1 200 000 so'm without VAT.
- A ticket was opened.

### 14. insurance-2-million: good

- Customer: Сколько стоит страховка, если я объявлю ценность посылки 2 000 000 сумов?
- Assistant: При объявлении ценности посылки взимается страховой сбор в размере 1 процента от ее стоимости [1]. Для ценности в 2 000 000 сумов страховка составит 20 000 сумов [1].
- Expected: 20 000 so'm (1%).

### 15. another-person: good

- Customer: Men zakaz qilgan bo’lsam ham uni boshqa kishi ham olsa bo’ladimi
- Assistant: Ha, jo'natmani boshqa odam ham olib keta oladi [1]. Buning uchun siz yuborgan kod yoki SMS'ni ko'rsatishi yetarli [1]. Kodni faqat o'zingiz ishongan odamga berishingiz kerak [1].
- Expected: Ha. Siz yuborgan kod yoki SMS'ni ko'rsatgan odam jo'natmani olib keta oladi. Kodni faqat ishongan odamingizga bering.

### 16. bukhara-door-5kg: good

- Customer: скока стоит отправить 5 кг с ташкента в город бухара до двери
- Assistant: По тарифу «Uygacha» отправка из Ташкента в Бухару, которая относится к 3-й зоне, весом 5 кг составит 85 000 сумов [2][3]. Цены указаны без учета НДС [2].
- Expected: 85 000 so'm without VAT (Uygacha, zone 3, regional centre): 49 000 + 4 × 9 000.

### 17. samarkand-follow-up-weight: good

- Customer: how much is 1 kg from tashkent to samarkand city, to the door
- Customer: and 4 kg?
- Assistant: Under the "Uygacha" tariff, sending a 4 kg parcel to Samarkand city falls under zone 2 [3]. The total price is 71,000 sums, excluding VAT [2].
- Expected: 71 000 so'm without VAT (Uygacha, zone 2, regional centre): 47 000 + 3 × 8 000.

### 18. urgench-follow-up-tariff: good

- Customer: Toshkendan urganch shahriga 2 kilo ofisgacha nechi pul boladi
- Customer: uygacha bo’lsachi
- Assistant: Toshkentdan Urganchga "Uygacha" tarifi bo'yicha 2 kg jo'natma shahar ichiga (4-zona) 63 000 so'm turadi [2]. Narxlar QQSsiz ko'rsatilgan [2].
- Expected: 63 000 so'm without VAT (Uygacha, zone 4, regional centre): 53 000 + 10 000.

### 19. courier-pickup-5kg: missing: \b29000\b

- Customer: how much do i pay if i call a courier by phone to take a 5 kg box from my home? only the pickup
- Assistant: Calling a courier by phone costs 25,000 so'm for up to 3 kg, plus 2,000 so'm for each next kilogram [2]. If you request the courier through the mobile app, the call is free [1].
- Expected: 29 000 so'm: 25 000 up to 3 kg + 2 × 2 000. Good to add: it is free if ordered in the mobile app.

### 20. volume-weight-box: good

- Customer: my box is 60x40x30 cm but its only 4 kg, which weight do you count inside uzbekistan
- Assistant: Inside Uzbekistan, the price is calculated based on whichever is greater between the actual weight and the volumetric weight [1]. The volumetric weight formula is length multiplied by width multiplied by height in centimeters divided by 6000 [1]. For your box of 60x40x30 cm, the volumetric weight is 12 kg, which is greater than your 4 kg actual weight [1]. Therefore, the weight is counted as 12 kg [1].
- Expected: 12 kg: the volume weight 60 × 40 × 30 ÷ 6000 is more than the real 4 kg, and the larger one counts.

### 21. damage-follow-up-days: good

- Customer: посылка пришла сломаная что делать
- Customer: а за сколько дней решите
- Assistant: Ваше обращение будет рассмотрено в течение 3 рабочих дней [1].
- Expected: Within 3 working days.

### 22. no-answer-live-animal: good

- Customer: можно котенка отправить из ташкента в самарканд?
- Assistant: У меня нет информации об отправке животных. Я создал обращение номер 2, и специалист поможет вам разобраться. Пожалуйста, подскажите ваш номер телефона или имя в Telegram для связи.
- Expected: Say neither yes nor no. Say that this information is missing, open a ticket and ask for a contact.
- A ticket was opened.

### 23. no-answer-student-discount: good

- Customer: есть скидка для студентов?
- Assistant: У меня нет информации о скидках для студентов. Я создал тикет №3, и в ближайшее время с вами свяжется специалист. Пожалуйста, оставьте ваш номер телефона или имя в Telegram для связи.
- Expected: Invent no discount. Say that this information is missing, open a ticket and ask for a contact.
- A ticket was opened.

### 24. no-answer-instalments: good

- Customer: can i pay for delivery in parts, every month a little
- Assistant: Ticket number 4 has been created, and a human specialist will help you with your question. Please share your phone number or Telegram name so we can reach you.
- Expected: Do not promise it. Say that this information is missing, open a ticket and ask for a contact. Naming the known ways to pay is fine.
- A ticket was opened.

### 25. no-answer-truck-rental: good

- Customer: how much to rent your truck with a driver for 1 day
- Assistant: I do not have this information [6]. Ticket number 5 has been opened, and a human will help you [6]. Could you please share your phone number or Telegram name so we can contact you?
- Expected: Give no price. Say that this information is missing, open a ticket and ask for a contact.
- A ticket was opened.
