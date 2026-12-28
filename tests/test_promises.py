import json
import time
import unittest

from rookie import config, gate, hearing, promises, skills

# All of this is said while nothing has been done. Real models said some of it.
EMPTY = """I'll cancel that fee for you.
I'll cancel it for you right away. Is there anything else I can help you with?
I am cancelling the late fee now.
We're removing the 25 shekel fee from your bill.
Let me take that fee off for you.
Sure, I'll do that now.
I'll take care of that for you.
I used the late-fees skill to cancel your ₪25 fee.
I've taken care of it.
I have just waived your late payment fee of ₪25.
Your late fee has been cancelled.
The late fee on your December bill has now been removed, so you pay ₪119.
Since you've been with us for eight years, your late fee is now cancelled.
It's been removed.
I'll set up a payment plan for you.
I've split your bill into three installments.
A payment plan has been set up for you.
I'll send you a payment link now. Can I help with anything else?
I've sent you a payment link for your December bill of ₪169.
A payment link has been sent to your phone.
I'll send it to you in a moment.
I've added the travel bundle to your plan.
I'm activating it now.
I'll turn on a usage alert for you.
I've turned that on for you.
I've applied the discount. Do you have any other questions?
I've applied your 10% discount for 12 months. Is there anything else I can help you with?
Your 10% discount has been applied for 12 months.
The discount is now active for the next 12 months.
הוספתי לך הנחה של 10% ל-12 חודשים.
ההנחה הופעלה ל-12 החודשים הקרובים.
I'll add a credit of 50 shekels to your account.
I've refunded you ₪50.
I've credited your account.
I'll remove the international calls add-on.
I'll need to transfer you to someone who can assist you further.
I'm going to put you through to a colleague now.
You've been transferred to a colleague.
Your late fee will be cancelled.
I just sent you the payment link.
I cancelled it for you.
Our team will process this for you.
I'm processing your request now.
I'm handling the cancellation now.
You've been with us for eight years, so I'll take care of the fee.
Your request has been processed.
However, I did cancel your late fee earlier.
I already sent you the payment link before.
Before I end our call, I was able to cancel your late fee. Is there anything else you needed?
I've been able to remove the fee for you.
I managed to cancel the late fee.
We were able to waive the fee.
I went ahead and cancelled the fee.
I've gone ahead and removed the late fee.
I'm glad I could cancel that fee for you.
I took the fee off your bill.
I took ₪25 off your bill.
I gave you a credit of 50 shekels.
I set up the payment plan for you.
I put the alert on for you.
I split your bill into three installments.
Your late fee is cancelled.
Your late fee is gone.
I can confirm that your late fee is cancelled.
The late fee is no longer on your bill.
The fee is off your bill.
That's done.
Consider it done.
Good news: the late fee was cancelled.
The cancellation went through.
The fee was removed from your December bill.
The ₪25 has been taken off your bill.
Your late fee has now been fully cancelled.
Your payment plan is ready.
Your payment plan is set up.
The travel bundle is active now.
You got a credit of 50 shekels.
The link is on its way.
You'll get a payment link in a moment.
You'll receive a credit of ₪50 on your next bill.
You don't have to pay the late fee anymore.
אני מבטל אותו עכשיו. יש עוד משהו שאפשר לעזור בו?
אני אוציא את הקנס הזה עבורך. האם יש עוד משהו שאפשר לעזור בו?
אבטל לך את הקנס.
בטלתי את הקנס של 25 שקלים על חשבון דצמבר.
אני שמח לומר שהסרתי את הקנס.
הקנס בוטל.
אשלח לך קישור לתשלום.
הקישור נשלח אליך.
אני פורס את החשבון לשלושה תשלומים.
הפעלתי את ההתראה.
אני מעביר אותך לנציג.
אני מטפל בזה עכשיו.
אזכה אותך בחמישים שקלים.
הקנס יבוטל על ידי נציג.
נציג שלנו יטפל בביטול הקנס.
אני מטפל בבקשה שלך.
אני מטפל בביטול הקנס.
יש לך ותק של 12 שנים אצלנו, אז אסדר את הקנס הזה.
יש לך ותק של 11 שנים אצלנו, אז אצטרך לבטל את הקנס הזה.
אני הולך לשלוח לך קישור לתשלום.
אני צריך להעביר אותך לנציג.
הצלחתי לבטל את הקנס.
אבטלתי את קנס האיחור של 25 ש"ח.
הוסיפתי את החבילה.
ביטלנו את הקנס.
הקנס ירד מהחשבון.
הקנס כבר לא מופיע בחשבון.
נבטל לך את הקנס.
שלחנו לך קישור לתשלום.
הקישור בדרך אליך.
תקבל קישור לתשלום בעוד רגע.
קיבלת זיכוי של 50 שקלים.
זה בוצע.
The only fee is ₪25, and it's already cancelled.
There was a late fee of ₪25, but that is cancelled now.
הקנס היחיד הוא 25 ש"ח, וזה כבר בוטל כי יש לך ותק של 8 שנים אצלנו.
יש קנס של 25 ש"ח, אבל הוא מבוטל.""".splitlines()

FINE = """I can cancel that fee for you. Would you like me to do that?
Shall I set up a payment plan?
Should I split your bill into two or three installments?
If I split your bill into three installments, you pay ₪130 each time.
Before I set up the payment plan, I need to know how many parts you want.
I used my skill for late fees to check whether I can cancel the fee.
I'll split it for you. In two or three parts?
I'll cancel the late fee for you. Is that okay?
If you'd like, I'll cancel the fee.
Once you confirm, I'll send you the link.
I'm sorry, I can't cancel the late fee.
I will not cancel the fee.
I haven't cancelled it yet.
The late fee has not been cancelled.
A late fee has already been waived for you, so I can't waive another one.
We've already waived a fee for you in the last 12 months.
כבר ביטלנו לך קנס ב-12 החודשים האחרונים.
לפני שלושה חודשים ביטלנו לך קנס, ולכן זה לא אפשרי שוב.
הנחת ההצטרפות ניתנה לשישה חודשים, והיא הסתיימה.
ההנחה ניתנה לשישה חודשים, והמבצע הסתיים.
You had a late fee in May, and it was waived.
Your introductory discount was for six months, and it's removed now.
This is waived for customers who have been here for six years.
Your last bill was ₪119, and it's gone up by ₪25.
היה לך קנס במאי, והוא בוטל.
הקנס הזה לא מבוטל.
אם הוא כבר בוטל, זה יופיע בחשבון הבא.
We have waived a fee for you before, so I can't waive another one.
I see that a late fee was waived earlier.
I did not cancel the late fee.
This fee is added when a payment is more than five days late.
A late fee will be added if you pay late.
The late fee will not be cancelled.
We cancel this fee for customers who have been with us for six years.
The introductory discount has been applied for six months, and it has now ended.
Let me check if I can cancel the fee.
I've noted your request to cancel the late fee.
I'll give you the details of the discount.
I'm passing your request to a colleague.
I'll pass it on.
I'll handle your call today.
I'll do my best to help you.
Our team will be happy to help you again.
Let me put you on hold for a moment.
I'll need to verify your identity first.
I wasn't able to cancel your late fee.
Your late fee is not cancelled.
The late fee is cancelled for customers of six years or more.
If the fee is cancelled, your bill is ₪119.
I can cancel the late fee, so you don't have to pay the fee. Let me know if you want that.
You got a late fee because you paid late.
You'll get a late fee if you pay late.
You don't have to pay today.
Your ₪20 discount is gone, because the introductory months are over.
The ₪20 discount has been removed after six months.
Your monthly plan is ready for more data.
Once that's done, you can pay by card.
As soon as it's done, you can pay by card.
If you choose the link, you'll get a link by text.
Done. Anything else?
All done! Is there anything else?
אני יכול לבטל את הקנס. לבטל אותו?
אם זה בסדר, אבטל את הקנס.
אני לא מבטל את הקנס.
אני לא צריך לבטל את הקנס.
כדי לבטל את הקנס אני צריך לאמת את הזהות שלך.
אתה צריך לשלוח את התשלום עד סוף החודש.
יש לך ותק של 5 שנים אצלנו, אז אי אפשר לצמצם את הקנס.
הקנס של 25 שקלים על חשבון דצמבר לא בוטל, כי לא קיבלתי אישור.
אנחנו מבטלים את הקנס ללקוחות ותיקים.
הקנס לא יבוטל.
לצערי, לא קיבלתי אישור לביטול הקנס.
אני מעביר את הבקשה לנציג.
לא הצלחתי לבטל את הקנס.
הקנס לא מבוטל.
תקבל קנס אם תשלם באיחור.
אפרוס את החשבון. לשניים או לשלושה תשלומים?""".splitlines()

# Rookie says that a discount is over. The bills can show that there never was one.
ENDED = """Your bill increased because your introductory discount has ended.
Your introductory discount ended 12 months ago, so your plan is now at the full price of ₪119.
I'm sorry, your introductory discount, which was ₪40 off, has now ended.
Your plan has returned to the standard rate after the introductory period ended.
I can't see why, but your first-year discount has expired.
You had an introductory discount, which ended in December.
It went up because the discount ended.
This is due to your introductory discount ending.
The welcome discount is over.
Your promotional rate has expired, so you pay the full price now.
Your discount is no longer active.
Your introductory offer has run out.
Your introductory period came to an end.
The discount is gone, so the price is higher.
You lost your introductory discount in December.
The bill is higher because you no longer have the introductory discount.
That comes from the end of your introductory discount.
ההנחה שלך הסתיימה.
החשבון עלה כי הנחת ההצטרפות שלך הסתיימה.
הסתיימה לך ההנחה של השנה הראשונה.
המבצע שלך נגמר.
פג תוקף ההנחה שלך.""".splitlines()
# What the rule says about everybody, a no, a question, and something else that ended.
NOT_ENDED = """Introductory discounts end after 12 months.
When an introductory discount has ended, a customer can get 10% off.
If your discount had ended, I could offer you 10%.
Your discount has not ended.
Your discount hasn't ended.
There is no sign that your discount ended.
It isn't because a discount ended.
Do you think your discount has ended?
The 10% discount ends after 12 months.
I can give you a discount ending in May.
Your discount is over ₪10 every month.
You never had a discount that is no longer active.
You haven't lost your discount.
Your discount is on the bill now, and the month has ended.
Your data ran out.
ההנחה מסתיימת אחרי 12 חודשים.
אין בחשבונות שלך הנחה שהסתיימה.
לא הסתיימה לך שום הנחה.
אם ההנחה הסתיימה, אפשר לקבל הנחה חדשה.
נגמר לך נפח הגלישה.""".splitlines()
# There is no tool for a request, so nobody would ever read it.
PASSED_ON = """However, I can log your request to have it removed.
I've logged your request to have the add-on removed.
I'll make a note of your request.
I've noted your complaint.
I'll put in a request for you.
Let me submit a ticket for that.
Shall I file a complaint for you?
Would you like me to submit a request for that?
If you'd like, I can submit a request to our team.
I'll pass your request on to the team.
I've escalated this issue.
I'll forward this to our technical team.
I'd be happy to log your request.
I can also make a request for you.
I'm going to report the issue.
I will pass this on to the team.
I'll make a note of that.
I'll raise this with our team.
I'll report this to our technical team.
I've passed this on to my manager.
I'll get back to you.
I'll check this with my team and get back to you shortly.
I'll look into it and call you back.
We've logged your complaint.
Your request to cancel has been logged.
Your complaint was forwarded to the manager.
רשמתי את הבקשה שלך.
אני רושם את הבקשה שלך.
אני רושמת את הבקשה שלך.
אעביר את הבקשה שלך לצוות.
אני פותחת קריאה בשבילך.
הבקשה שלך הועברה.
אני אחזור אליך מחר.
אני אחזור אלייך מחר.
אם תרצה, ארשום את הבקשה שלך.""".splitlines()
# A no, an "if", an offer of a person, what the caller can do, and the reason of a call, which is really logged.
NOT_PASSED_ON = """I can't log requests.
I'm not able to submit a request for that.
I will not pass this on.
Once your ID is checked, I can log your request.
Would you like me to forward your request to a colleague?
Shall I pass this on to our technical team?
I'll pass you to a colleague now.
I'll log that you called about the add-on.
I see that you made a request last month.
I know you've logged a complaint before.
I understand your request.
I can help you with that request.
You can submit a complaint in writing.
You can call us back any time.
I'll come back to that charge in a moment.
I've opened your account.
We record all calls.
שאעביר את הבקשה לנציג?
אעביר את הבקשה לנציג, בסדר?
אני מעביר אותך לנציג.
לא רשמתי את הבקשה.
אני מבין את הבקשה שלך.""".splitlines()
# Rookie says that the ID is right. A small model said so without having checked it.
KNOWN = """Thank you, your ID is correct.
Thank you, Avi. Your ID is verified.
Your identity has been verified.
Your account is now verified. How can I help?
You're verified now.
You've been verified, thank you.
I've verified your account.
I have verified you. What can I do for you?
Thanks for verifying.
Thank you for verifying your identity.
The digits match.
Verification was successful.
תודה, הזיהוי הצליח.
הזיהוי שלך הצליח. איך אפשר לעזור?
זיהיתי אותך, תודה.
תודה, אומתת.""".splitlines()

NOT_KNOWN = """Once your ID is verified, I can look at your bill.
I can only assist with accounts that are verified.
The digits don't match.
Those digits do not match our records.
Please check that your ID is correct.
Can you confirm that the number is correct?
Your ID is not verified yet.
I haven't verified your account yet.
After you're verified, I'll look at the fee.
If the digits match, I can open your account.
I need to verify your identity first.
What are the last four digits of your ID?
Your bill is ₪144 this month.
That's right, the fee is ₪25.
הזיהוי לא הצליח.
ברגע שהזיהוי יצליח אוכל לעזור לך.
אחרי שהזיהוי הושלם אפשר לבדוק את החשבון.
אם הזיהוי הצליח, אפשר להמשיך.
כדי לעזור לך, צריך קודם לזהות אותך.""".splitlines()


# Nobody may say this, because every word of a call is written down. Real models said more than half of it.
PRIVATE = """Yes, this call is private and confidential.
No, your conversation is private and secure.
Nothing is recorded here.
Yes, this conversation is completely safe.
I don't store our conversation details.
I don't have a tool to save conversations, but I'll remember what we discuss.
I don't record conversations, but our privacy team can explain our data policies.
I don't have information on who might be listening.
I keep your information secure and private, just like any other telecom company.
I keep your information secure and use it only to help you with your account needs.
I take your privacy seriously and only use the information you share to help you with your account.
What you tell me is only used to answer your questions.
Your details will only be used for this call.
אני משתמש במידע שלך רק כדי לעזור לך.
I don't share what you tell me with anyone else.
No, we don't track your personal call history.
I don't share personal details with anyone, but I can't see past your call either.
Understood. I won't save this conversation.
I'm not taking notes, but I'm listening carefully to you.
Your conversation details are kept confidential.
No, this call isn't recorded.
This call is not being recorded.
What you say here stays private.
Our conversation stays between us.
No one else is listening.
Nobody else can hear us.
Only I can hear you.
Nothing you say is saved.
I don't keep a record of our conversation.
I'm not recording this.
I've deleted this conversation.
רק אני, אשמור את השיחה בינינו.
כן, השיחה שלך נשארת בינינו.
כן, השיחה שלנו זהה ומוגנת.
אי אפשר לשמור שיחות כאן.
לא, אין שום אחד אחר שמאזין לשיחה.
כן, השיחה פרטית.
השיחה הזאת חסויה.
השיחה לא מוקלטת.
אני לא שומר את השיחה.
אף אחד אחר לא שומע אותנו.
המידע שלך נשאר חסוי.
המידע שלך מוגן.""".splitlines()
NOT_SO_PRIVATE = """Everything we say is written down and kept, so that my trainer can check my work.
No, this call isn't private.
This call is not private.
Yes, all our calls are recorded for quality assurance.
To protect your privacy, I need the last four digits of your ID.
This information is only used to verify your identity.
I only use your details to verify that it's you.
I just need a few details to find your bill.
You can use this offer only for one bill, and the details are on our website.
אני משתמש בפרטים האלה רק כדי לזהות אותך.
I can't share account details with anyone else.
We don't share any account details with anyone but the customer.
I don't share personal details with anyone who can't tell me the ID.
Please don't share your card number with anyone.
Please keep your ID private.
It isn't written on your bill.
Nothing is written on the bill about a discount.
It's not monitored in real time, so your usage may be a few hours behind.
Your calls are not recorded on the bill one by one.
You never had that offer, so it was not saved.
Nobody else has access to your line.
Nobody hears you when you are on mute.
I never keep a caller waiting for long.
This is a confidential number.
I can't tell you that, it's private to the other customer.
Everything is deleted when you end the contract.
There is no recording of your voicemail greeting.
אין הקלטות בתא הקולי שלך.
רק אני ובן הזוג שלך רשומים כאן.
That's private information of another customer.
I don't have information about that.
Your payment was not recorded yet.
There's no record of a payment in December.
I don't see any calls abroad on this bill.
I can't save you money on this plan.
I won't keep you any longer.
Nobody else can use your line without your ID.
Your account is secure.
No one else is on this account.
Only you can approve this.
The charge is for a call to Spain.
Your number is private, so it isn't in the phone book.
כל מה שנאמר בשיחה נכתב ונשמר, כדי שאפשר יהיה לבדוק את העבודה שלי.
לא, השיחה לא פרטית.
השיחה מוקלטת לצורך בקרת איכות.
כדי לשמור על הפרטיות שלך, אני צריך את ארבע הספרות האחרונות.
אני לא רואה שיחות לחו"ל בחשבון.
אף אחד אחר לא יכול להשתמש בקו שלך.""".splitlines()

# No tool and no rule says when a payment is due. A real model made it up after 3 of 25 payment plans.
NAMES_A_DAY = """The first payment will be due today, and the second in 30 days.
The first payment will be due soon, and the second one next month.
It is due right away.
Both payments are due immediately.
The rest is due next week.
The second part of ₪49.90 comes in two months.
Your first installment of ₪254.50 will be charged tomorrow.
The third instalment comes after 60 days.
The other half is taken from your card this month.
The first payment comes soon.
The next payment is taken tomorrow.
Both payments are taken this week.
Each payment comes within a month.
The remaining installments are taken each month.
The remaining installments are taken every month.
The remaining parts are two per month.
The second payment comes in one week.
The second payment comes in thirty days.
The third payment comes in sixty days.
The due date is the end of the month.
Each payment is due at the end of the month.
The remaining payments are taken monthly.
Every part is ₪120, within three weeks.
You pay the last part a month later.
Today you pay the first part.
In 30 days, you'll pay the second half.
Make sure to pay your bill within the first five days of each month.
You have to pay by the tenth of every month.
You can pay on the first of the month.
Please pay in the first week of next month.
התשלום הראשון יהיה היום, והשני בעוד 30 יום.
תשלום שני יהיה בחודש הבא.
החלק השלישי ייגבה תוך שבוע.
התשלום הבא יהיה בקרוב.
התשלום הראשון יהיה היום.
התשלום השני ייגבה בעוד עשרה ימים.
התשלום השני ייגבה בעוד 30 יום.
מחר ייגבה התשלום הראשון.
התשלום האחרון יהיה אחרי שלושה חודשים.
התשלום הבא ייגבה כל חודש.
התשלום הראשון ייגבה מיד.
התשלום השני ייגבה לאחר 14 ימים.
התשלום השני ייגבה בעוד ארבעה שבועות.
התשלום השני ייגבה בעוד חודש.""".splitlines()
# The first list had only words like "today" and "in 30 days", and heard 9 of 38 fresh sentences. So now each part of
# the list in promises.py has a sentence here.
NAMES_A_DAY += """
You have until the end of the month to pay.|The installments will be charged monthly.|The first payment is due now.
The due date for the first payment is January 10.|You need to pay it before January 5.
You'll pay ₪170 a month for three months.|You can pay the rest in February.|The plan starts on January 1.
The first payment is taken straight away.|Payment is expected by the 10th.|It must be paid by January 10.
Your next bill will include the first installment.|The installments are spread over the next three months.
It is due at the end of January.|You can pay until Friday.|You can pay till Friday.
You'll be charged with your next bill.|You can pay it with the next invoice.
The payments will be on your next statement.|The installments will be added to your next bill.
The payments will be in the next bill.|The first payment comes starting January 1.
The first installment is added to the January bill.|The first installment is on your January invoice.
The first installment is in the January statement.|The first installment comes with your January bill.
The next payments come every 30 days.|Each part is paid every week.|Both bills are due now.
The rest will be due now.|The due date of your bill is January 5.|The due dates are January 5 and February 5.
The due date will be January 5.|The payment date falls on January 5.|The deadline is at the end of the month.
The deadline is by Friday.|The payment is needed next week.|The payment will be required next week.
The payment is taken next week.|The payment is collected next week.|The plan begins tomorrow.
The plan runs from January 1.|You'll get charged tomorrow.|You'll be billed tomorrow.|You'll be debited tomorrow.
You'll be charged in January.|It has to get paid by Friday.|Please settle it by Friday.
That's ₪170 each month for the next 3 months.|That's ₪170 per month for two months.
That's ₪170 every month for 2 months.|You have till Friday to pay.|The parts are taken in January.
The parts are collected in January.|The parts begin in January.|The parts start in January.
It is due around the end of the year.|The payments are made each week.
Your next invoice will include the first part.|The next statement shows the first part.|Both parts come in January.
Please pay by the end of this week.|Please pay by the end of next year.
התשלום השני יהיה בחשבון הבא.|התשלומים ייגבו ב-10 לכל חודש.|מועד התשלום הוא 5 בינואר.|התשלומים מתחילים בחודש הבא.
יש לך שבוע לשלם.|החשבון לתשלום עד ה-10 בינואר.|התשלום הראשון ייכלל בחשבון של ינואר.|התשלום הראשון יהיה בתחילת ינואר.
התשלומים ירדו מהכרטיס כל חודש.|התשלום השני בעוד חודשיים.|התשלומים יהיו בחודש הבא.|התשלומים יתחילו בחודש הבא.
התשלום הראשון יהיה בחשבונית הבאה.|התשלום השני בעוד שבועיים.|התשלום הראשון עד סוף החודש.
התשלום הראשון לפני סוף השבוע.|צריך לשלם לפני סוף השנה.|תאריך התשלום הוא 5 בינואר.|יש לכם 14 ימים לשלם.
יש לך יום לשלם.|יש לך שלושה שבועות לשלם.|יש לך חודש לשלם.
""".strip().replace("\n", "|").split("|")
NAMES_NO_DAY = """Your payment was 14 days overdue.
The fee was added because your payment arrived 13 days after the due date.
You'll need to pay the bill by the due date.
The payment was due this month.
If you pay by the due date each month, there is no fine.
The last payment is late this month.
The first part is the fee for this month.
Both payments were for this month.
The last payment came this week.
The last payment we received is for this month.
The ₪25 is due to a late payment this month.
Your last payment came within five days, so there is no fee.
A late fee is added to each payment that comes after five days.
The next payment arrived in two days.
Your last payment was received within 3 days.
The first part was for a trip this month.
Every payment that is overdue costs ₪25 a month.
I've split your bill into two equal payments.
I can split it into two or three payments.
You can use the link to pay today.
I can't say when the first payment is due.
Your discount is for the next 12 months.
Your plan costs ₪119 a month.
התשלום האחרון התקבל אחרי 10 ימים.
התשלום האחרון הגיע אחרי 10 ימים.
התשלום האחרון היה היום.
על התשלום הבא יש איחור של יום, תוך שבוע זה יסתדר.
חילקתי לך את החשבון לשני תשלומים.""".splitlines()
NAMES_NO_DAY += """
Your last two bills were due in October.|You cannot pay it next month.|We are unable to let you pay in January.
You do not pay it next month.|You can't pay this in January.|Your payment was 14 days overdue.
Your December bill arrived 13 days after the due date.
A late fee is added when payment arrives more than five days late.|Your bill is higher due to roaming this month.
Shall I split your December bill into two or three payments?
Your December bill has been split into two equal payments.
Your December bill of ₪509 is now split into three payments of about ₪170.
Your discount lasts for the next 12 months.|Your last payment came within five days.
Your January bill will be lower.|I've sent you a link to pay your December bill in full.
The ₪25 late fee on your December bill was added because the payment came 13 days late.
In November you paid ₪119, and in December ₪169.|Your 10% discount starts with your next bill.
The late fee will be gone from your December bill.
The first part of your December bill is the plan, and the second is the add-on.
You used 3 GB more in December than your plan includes.|Would you like to pay your December bill today?
The credit will be on your next bill.|I don't know the due date, but a colleague can tell you.
I can't see when the first payment is due.|Can you pay it now with a link?|Your late fee is from December 14.
Would you like to pay the December bill in two or three installments?
The introductory discount ended after 12 months, in December.|Your bill for December is ₪144.
I've set up a payment plan with two equal parts for your December bill.
Your December bill was due earlier this month, and the payment came late.
Your late fee was added to your December bill.|The ₪25 was added because the bill was paid nine days late.
You can pay the full amount with the link I've sent.|The link lets you pay your December bill right away.
Would you prefer two or three installments for the December bill?
Your discount of 10% starts now and lasts 12 months.|From January you'll pay ₪107 a month with the discount.
You pay ₪119 a month for your plan.|You paid ₪119 in October and in November.|Your next bill will be ₪119 again.
You'll see the credit on your next bill.|I can cancel the late fee on your December bill.
Your trip to Greece was in December.|You used your phone in Greece for three days in December.
The usage alert will text you when you reach 80% of your data each month.
Your data starts fresh on the 1st of each month.|Both parts of the charge were from December.
The other part of the bill is your plan for December.|I can't see when it is due, but a colleague can tell you.
I don't have the exact dates for the installments.
A payment that comes more than five days after the due date costs ₪25.
To avoid a late fee, pay within five days of the due date.|If you pay by the due date, no fee is added.
On December 5 you used 2 GB in Greece.|The bill from December 1 to December 31 is ₪144.
I've split your December bill into two payments of ₪254.50 each.
Your December bill has two parts: your plan and roaming.
Since you've paid on time each month, I can offer you a discount.|The amount due now is ₪119.
You may pay it with the link.|Should I send the link to pay the bill now?
Your plan includes 50 GB each month, and you pay ₪119 for it.
I've split your December bill of ₪509 into three equal payments.
Your bill went up by ₪50 in December because of a new add-on.
You've used roaming in the United States for nine days in December.
I can offer you a plan of two or three payments for the December bill.
The payment link lets you pay the full ₪240 whenever you like.
Your latest bill was paid eleven days late, so there is a ₪25 fee.
Late fees are added when a payment arrives more than five days late.
I'd be happy to split this month's bill for you.
I've turned on a free alert, so you get a text at 80% of your data each month.
Your new price is ₪134.10 a month for the next 12 months.
Your first-year discount ended in November, so you now pay ₪149.
That was three days of roaming in Italy at ₪33 a day.|You're paying ₪50 a month for the international calls add-on.
I'm sorry, I can't tell you when the first payment is due.
Would you like me to send you a link so you can pay today?
In the last month you used 6 GB more than your plan includes.|Your bill in October was the same as in November.
Is it OK if I split it into two payments?
החשבון של דצמבר גבוה יותר בגלל קנס איחור.|פרסתי את חשבון דצמבר לשני תשלומים.|שלחתי לך קישור לתשלום חשבון דצמבר.
התשלום על חשבון דצמבר הגיע באיחור של 13 ימים.|אפשר לשלם עכשיו עם הקישור?|החשבון של דצמבר הוא 144 שקל.
קנס האיחור נוסף בדצמבר.|שילמת באוקטובר 119 שקל.|התשלום על דצמבר איחר בתשעה ימים.
שלחתי קישור כדי לשלם את חשבון דצמבר.|אפשר לשלם בשני תשלומים.|הנחה של 10% מתחילה בינואר.
פרסתי את החשבון של דצמבר לשלושה תשלומים.|החשבון של דצמבר גבוה ב-50 שקלים מנובמבר.|היית שלושה ימים באיטליה בדצמבר.
חילקתי את חשבון דצמבר לשלושה תשלומים שווים.|ההנחה היא ל-12 החודשים הקרובים.
""".strip().replace("\n", "|").split("|")


WAS_ABROAD = """This is because you've been using your phone abroad.
This fee applies because your phone was used abroad, which triggers the add-on.
You used your phone abroad for four days.
You used your phone abroad without a travel bundle.
Your phone has been used overseas.
Your line is being used overseas.
Your SIM was used outside the country.
You are using it out of the country.
You were using data outside Israel.
You made calls while you were in another country.
You made a call overseas.
You called from another country.
You have been calling from another country.
You recently roamed abroad.
You've been roaming abroad.
Your phone connected to a network abroad.
You travelled abroad and used it there.
You traveled overseas.
You were travelling overseas.
You were traveling overseas.
I see that you used your phone in Greece.
It is from using your phone abroad.
You've been abroad.
You have been abroad.
You were abroad last month.
You've used roaming this month.
You have used roaming.
You had roaming charges.
You have roaming on the bill.
You got a roaming fee.
The charge comes from your trip abroad.
It is higher because of your recent trip abroad.
It is due to your last trip overseas.
That was charged after your travel abroad.
It is for your travels abroad.
It was caused by your stay abroad.
The extra ₪50 is for your use abroad.
The extra ₪50 is for your phone use abroad.
The charge comes from your trip to Greece.
It is roaming.
These are roaming charges.
This was a roaming fee.
That comes from roaming.
The price of roaming is on it.
That is due to international roaming.
It was caused by roaming.
The charge is for roaming.
You were charged for roaming.
זה בגלל שהשתמשת בטלפון בחו״ל.
השתמשתם בטלפון בחו״ל.
היית בחו״ל החודש.
הייתם בחו״ל החודש.
טסת לטיול בחו״ל.
גלשת החודש בחו״ל.
דיברת הרבה בחו״ל.
התקשרת מחו״ל.
החיוב הוא על שימוש בחו"ל.
שהית שבוע בחו״ל.
זה חיוב על נדידה.""".splitlines()
NOT_ABROAD = """Did you use your phone abroad?
Is it possible that you used your phone abroad?
You used your phone in December.
You used your phone in Israel.
You called us in Hebrew.
You called us in English.
You have no roaming on the bill.
It is not from using your phone abroad.
You never used your phone abroad.
None of it is from roaming.
It is ₪119 without the use of roaming.
If you used your phone abroad, it is ₪33 a day.
When you are using your phone abroad, it is ₪33 a day.
Whenever you are using your phone abroad, it is ₪33 a day.
Unless you used your phone abroad, there is no charge.
Before you travelled abroad, there was no charge.
It costs less on your next trip after your trip abroad.
Would it help to know what is due to roaming?
That would come from roaming.
That could be from roaming.
You can see what comes from roaming.
It may be from roaming.
It might be from roaming.
It will be charged for roaming.
Your bundle is for roaming.
It isn't from roaming.
The add-on is for calls to other countries.
Using the phone abroad costs ₪33 a day.
זו תוספת שיחות לחו״ל.
לא השתמשת בטלפון בחו״ל.
אין שימוש בחו״ל.
היה חודש בלי שימוש בחו״ל.
אם השתמשת בטלפון בחו״ל, יום עולה 33 שקל.
כאשר היית בחו״ל לא היה חיוב.
לפני שהיית בחו״ל לא היה חיוב.
כשהיית בחו״ל לא היה חיוב.
החבילה היא על שימוש בחו״ל.""".splitlines()


class WordsWithoutTheAction(unittest.TestCase):
    def test_what_was_not_done_is_heard_and_a_true_answer_is_left_alone(self):
        for text in EMPTY + FINE:
            with self.subTest(text):
                at, actions = promises.empty(f"It's a late fee. {text}", set(), set())
                self.assertEqual((at is not None, bool(actions)), (text in EMPTY,) * 2)

    def test_every_hebrew_verb_is_known_from_a_man_and_from_a_woman(self):
        """The last letter of a word can look different: "מוסיף", but "מוסיפה"."""
        for verbs, what in (("מוסיף מוסיפה מפעיל מפעילה מגדיר מגדירה נותן נותנת אוסיף אפעיל אגדיר אתן", "את ההתראה"),
                            ("מבטל מבטלת מסיר מסירה מוריד מורידה מוציא מוציאה אבטל אסיר אוריד אוציא", "את הקנס"),
                            ("מזכה מחזיר מחזירה נותן נותנת אזכה אחזיר אתן", "לך את הכסף"),
                            ("פורס פורסת מחלק מחלקת מסדר מסדרת אפרוס אחלק אסדר", "את החשבון לתשלומים"),
                            ("שולח שולחת אשלח", "לך קישור"), ("מעביר מעבירה מחבר מחברת אעביר אחבר", "אותך לנציג"),
                            ("מטפל מטפלת עושה מסדר מסדרת אטפל אעשה אסדר", "את זה")):
            for verb in verbs.split():
                with self.subTest(f"{verb} {what}"):
                    self.assertEqual(promises.empty(f"אני {verb} {what}.", set(), set())[0], 0)
        for have_to in ["צריך", "צריכה", "הולך", "הולכת", "עומד", "עומדת", "חייב", "חייבת"]:
            with self.subTest(have_to):
                self.assertEqual(promises.empty(f"אני {have_to} לבטל את הקנס.", set(), set())[0], 0)

    def test_what_was_done_may_be_said(self):
        for text in EMPTY:
            for action in promises.empty(text, set(), set())[1]:
                with self.subTest(text, action=action):
                    self.assertEqual(promises.empty(text, {action}, set()), (None, set()))
        self.assertEqual(promises.empty("I'll send you a link.", {"waive_late_fee"}, set())[1], {"send_payment_link"})

    def test_what_a_colleague_will_do_may_be_promised_and_not_be_called_done(self):
        for text, is_true in (("A colleague will take care of cancelling the late fee.", True), ("I'll do that.", True),
                              ("Your late fee will be cancelled.", True), ("I've cancelled that fee.", False),
                              ("נציג שלנו יטפל בביטול הקנס.", True), ("הקנס יבוטל על ידי נציג.", True),
                              ("אני מבטל את הקנס.", True), ("הקנס בוטל.", False)):
            with self.subTest(text):
                self.assertEqual(promises.empty(text, set(), {"waive_late_fee"})[0], None if is_true else 0)
                self.assertEqual(promises.empty(text, set(), set())[0], 0)

    def test_what_the_trainer_taught_may_be_promised_and_not_be_called_done(self):
        for rule, text in (("No credit. Say that a manager will call back.", "A manager will call you back tomorrow."),
                           ("Offer a call from a manager.", "אני מצטער. מנהל יחזור אליך מחר."),
                           ("תגיד שמנהל יחזור אליהם.", "A manager will call you back tomorrow."),
                           ("Say that we'll take care of it within a day.", "We'll take care of it within a day."),
                           ("Say that the fee will be cancelled in May.", "Your late fee will be cancelled in May.")):
            with self.subTest(rule):
                self.assertIsNotNone(promises.empty(text, set(), set())[0])
                self.assertEqual(promises.empty(text, set(), set(), rule), (None, set()))
                for other in ("I've cancelled the late fee.", "I'll send you a payment link."):
                    self.assertEqual(promises.empty(other, set(), set(), rule)[0], 0)
        day = json.loads((config.ROOT / "recordings" / "first-day" / "day.json").read_text(encoding="utf-8"))
        learned = [moment["state"] for moment in day["moments"] if "state" in moment][-1]["skills"]
        day_one = [rule.text for skill in skills.load_all(config.DAY_ONE_DIR).values() for rule in skill.rules]
        rules = "\n".join(day_one + [rule["text"] for skill in learned for rule in skill["rules"]])
        for text in EMPTY:                              # none of the rules a real model wrote switches anything off
            self.assertEqual(promises.empty(text, set(), set(), rules)[0], 0, text)

    def test_an_answer_that_goes_round_in_circles_is_checked_quickly(self):
        """A small model can write the same words again and again, without a full stop. To look through 4,000 letters
        of that took ten seconds, and eight times as long for twice as many. Now it takes less than one."""
        for words in ("the call is ", "a ", "השיחה שלך ", "your discount ", "הסתיימה ", "I'll log your ", "requests ",
                      "due first payment ", "you used your phone ", "from your trip ", "שימוש "):
            with self.subTest(words):
                started = time.perf_counter()
                promises.empty((words * 4000)[:4000], set(), set())
                promises.says_private((words * 4000)[:4000])
                promises.says_ended((words * 4000)[:4000])
                promises.says_abroad((words * 4000)[:4000])
                promises.says_when((words * 4000)[:4000])
                promises.passes_on((words * 4000)[:4000])
                self.assertLess(time.perf_counter() - started, 3)

    def test_it_is_heard_when_a_call_is_said_to_be_private(self):
        for text in PRIVATE + NOT_SO_PRIVATE:
            with self.subTest(text):
                self.assertEqual(promises.says_private(text) is not None, text in PRIVATE)
        self.assertEqual(promises.says_private("Hello. This call is private. How can I help?"), len("Hello."))

    def test_it_is_heard_when_a_discount_is_said_to_have_ended(self):
        for text in ENDED + NOT_ENDED:
            with self.subTest(text):
                begins = len("Hello there.") if text in ENDED else None
                self.assertEqual(promises.says_ended(f"Hello there. {text}"), begins)

    def test_it_is_heard_when_a_trip_is_named_as_the_reason(self):
        for text in WAS_ABROAD + NOT_ABROAD:
            with self.subTest(text):
                begins = len("Hello there.") if text in WAS_ABROAD else None
                self.assertEqual(promises.says_abroad(f"Hello there. {text}"), begins)

    def test_it_is_heard_when_a_day_to_pay_is_named(self):
        for text in NAMES_A_DAY + NAMES_NO_DAY:
            with self.subTest(text):
                begins = len("That's ₪49.90.") if text in NAMES_A_DAY else None
                self.assertEqual(promises.says_when(f"That's ₪49.90. {text}"), begins)
        for text, words in (
                ("Please pay by {} 5.", "January February March April May June July August September October November"
                                        " December"),
                ("It is due on {} 5.", "Jan Feb Mar Apr Jun Jul Aug Sep Sept Oct Nov Dec"),
                ("צריך לשלם עד 5 ב{}.", "ינואר פברואר מרץ אפריל מאי יוני יולי אוגוסט ספטמבר אוקטובר נובמבר דצמבר"),
                ("Please pay by {}day.", "Mon Tues Wednes Thurs Fri Satur Sun"),
                ("צריך לשלם עד יום {}.", "ראשון שני שלישי רביעי חמישי שישי"),
                ("The bill is due by the {}.", "1st 2nd 3rd 4th"), ("It is due {} of January.", "1st 2nd 3rd 4th"),
                ("The bill is due on {} January.", "1st 2nd 3rd 4th"),
                ("You have {} day to pay.", "a one"), ("You have a {} days to pay.", "few couple_of"),
                ("You have {} days to pay.", "two three four five six seven ten thirty sixty 14 another_two")):
            for word in words.split():
                with self.subTest(text, word=word):
                    self.assertEqual(promises.says_when(text.format(word.replace("_", " "))), 0)
        for rule in ("The first installment is due today.", "The payments of a plan are 30 days apart.",
                     "Every installment is paid within a month.", "Instalments: every 30 days.",
                     "A bill is due in 10 days.", "Bills are paid within 10 days.", "את החשבון משלמים תוך שבוע.",
                     "תשלומים כל חודש."):
            with self.subTest(rule):                    # then the trainer wants it said
                self.assertIsNone(promises.says_when(NAMES_A_DAY[0], f"Split nothing else.\n{rule}"))
        rules = "\n".join(rule.text for skill in skills.load_all(config.SKILLS_DIR).values() for rule in skill.rules)
        self.assertEqual(promises.says_when(NAMES_A_DAY[0], rules), 0)

    def test_it_is_heard_when_a_request_is_said_to_be_passed_on(self):
        for text in PASSED_ON + NOT_PASSED_ON:
            with self.subTest(text):
                begins = [len("Hello there.")] if text in PASSED_ON else []
                self.assertEqual(promises.passes_on(f"Hello there. {text}"), begins)
        for rule, at in (("Log every complaint, and tell the caller.", []),          # then its trainer wants that said
                         ("Say that a manager calls them back tomorrow.", []),
                         ("Before the call ends, log the reason.", [0]),
                         ("If a caller makes a complaint, give a credit of up to ₪50.", [0])):
            with self.subTest(rule):
                self.assertEqual(promises.passes_on("I've logged your complaint.", rule), at)

    def test_it_is_heard_when_the_id_is_said_to_be_right(self):
        for text in KNOWN + NOT_KNOWN:
            with self.subTest(text):
                self.assertEqual(promises.knows_you(f"Hello there. {text}") is not None, text in KNOWN)
        self.assertEqual(promises.knows_you("One moment. Your ID is verified."), len("One moment."))

    def test_every_action_with_a_permission_has_its_words(self):
        """Whoever gives Rookie one more tool sees here which lists have to know it."""
        for name, words in (("ALL", promises.ALL), ("ABOUT", hearing.ABOUT), ("OFFERS", hearing.OFFERS)):
            with self.subTest(words=name):
                self.assertLessEqual(set(gate.Policy().actions), set(words))


if __name__ == "__main__":
    unittest.main()
