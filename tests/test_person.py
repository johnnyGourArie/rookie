"""Who gets a person: callers who ask for one, and callers with a wish that no rule is about.

Each sentence is here for a part of the lists in hearing.py: take that part out, and one of these tests fails.
"""
import shutil
import tempfile
import unittest
from pathlib import Path

from rookie import config, gate
from rookie.config import HEBREW
from rookie.hearing import TAKE_OFF, asks_for_a_person
from rookie.lines import A_PERSON, HANDOVER
from rookie.loop import Call
from rookie.models import Reply
from rookie.tools import Account
from rookie.trace import Trace

from .helpers import Script, customer, use
from .test_loop import CANCEL, READY, call_with


def rows(text):
    return text.strip().replace("\n", "|").split("|")


# "I want to talk to a person" and four more are from calls with the real model. It did not pass on two of them.
WANTS_ONE = rows("""
I want to talk to a person.|I want to speak to a human being.|Can I speak to somebody?|Let me speak to your manager!
Give me somebody who knows what they are doing.|Put me through to a person.|Transfer me to an agent.
Connect me to a representative.|I'd prefer a person.|I don't want to speak with an AI.
Is there anybody else I can speak to?|I would like to be transferred to a person.|Can you put a human on the line?
Is there a human there?|I'd like to speak with your supervisor, please.|Is a manager available?
Can someone human help me?|I refuse to talk to an AI.|Switch me to a person.|Can I have a human, please?
May I speak to an actual person?|Could I speak with somebody in person?|I want a real person to help me.
Get me any supervisor.|Is there some manager I can speak to?|I want another representative.|Give me a live person.
I want to talk to a proper manager.|Let me talk to a different person.|I want to speak to a senior manager.
Transfer me to the next operator.|I want to talk to a member of staff.|I want a human being.|Give me somebody real.
Give me a real one.|I want to talk to a live agent about my bill.|I want customer support.|Give me customer care.
I want to talk to tech support.|Give me technical support.|I want to speak to the director.
Can I talk to an employee?|I want a person now.|I need a manager right away.|I need a manager right now.
I want a person today.|I'd like a human instead.|I demand a supervisor immediately.|I would like a manager please.
Find me someone to talk to.|Get me someone to speak to.|Find me somebody to call me.
Get me someone to take this call.|Let me speak to someone from your company.|Give me someone from your side.
Get me someone on the phone.|Get me somebody on the line.|Give me someone who can really help.
Give me someone who can actually do something.|Give me someone who understands this.
Let me talk to someone who is in charge.|Let me talk to someone who decides.|Give me someone who speaks English.
Can I speak to anyone there?|Can I talk to an assistant?|I don't want to talk to the computer.
I won't talk to your bot.|I hate talking to this machine.|I don't want to speak to a chatbot.
I'd prefer talking to a person.|How about speaking with a manager?|I want to be put through to a manager.
I'd like to be connected to a colleague.|Is there someone I can talk to?|Is there anybody that I can speak to?
Is there anyone who I can talk to?|Is there a manager to speak to?|Is anybody else able to help me?
Is there someone else who can do it?|Who else can help me?|Who else can I talk to?|Who else can I speak to?
Is a supervisor around?|Could a manager please call me?|Can a human speak with me?|Can a human take this call?
Can a colleague check it?|Can your manager look at this?|Can a supervisor deal with this?|Can I get a person?
Give us a person.|Bring me your boss.|I'd rather have a person.|Pass me to a colleague.|Send me to a person.
Hand me over to a person.|Transfer me please.|Transfer me now.|Transfer me over.|Connect me then.
Pass me on, please.|Pass me over.|Yes, a human.|OK, a manager.|Okay, an operator.|Please, a person.
Hello, a representative.|Hi, customer service.|Real person.|Manager now!|Manager right now!
I would not talk to a robot.|I never talk to robots.|I'm sick of talking to machines.
I'm tired of talking to robots.|I'd like a woman rather than a bot.|I prefer a woman, not a robot.
Give me a man, not a machine.|Get me a woman, not a bot.|I said a woman, not an AI.
I want to be helped by a person, not by a robot.|I want to hear from a human, not from a machine.
I want a human operator.|I want a human assistant.|Human operator.|Live operator.|No, just a person please.
The agent, please.|Another agent.|I wouldn't talk to a robot.|I need somebody who can think, not a robot.
I'd like someone with a brain instead of a machine.|I want to talk to a woman, not to a robot.
I'd like to talk to a man, not with a machine.|I want you to call a manager.
I'd like to speak with somebody in your billing team.|Get me someone at your department.
Let me talk to someone from your sales department.|Let me talk to whoever is in charge.
I'm asking for a human, for the third time.|I asked for a manager!|Could somebody from customer service call me?
Can anyone from your side call me?|I'd prefer to discuss this with a human.|I want to sort this out with a manager.
I'd like to settle this with someone in charge.|May I have a word with your manager?|I demand to see your boss.
Escalate this, please.|How do I reach a human?|Can a colleague take over?|Can a person speak to us?
Can a person talk to us?|I need to reach someone in charge.
אני רוצה לדבר עם נציג אנושי.|תן לי לדבר עם מישהו אחר.|נציג, בבקשה.|אני לא מוכן לדבר עם מחשב.
אני צריכה לדבר עם אחראי.|אני רוצה לדבר עם אדם אמיתי ולא עם מכונה.|יש שם מישהו שאפשר לדבר איתו?|תחבר אותי למוקדן.
אני מבקשת לדבר עם מנהלת.|תנו לי מנהל!|תני לי מנהל בבקשה.|אפשר בבקשה לדבר עם בן אדם?|אני מעדיף לדבר עם בן אדם.
תעביר אותי למישהו אחר.|מנהל, עכשיו!|אני רוצה בן-אדם.|תן לי בנאדם.|אני רוצה לדבר עם מוקדן.|אפשר מוקדנית?
תן לי שירות לקוחות.|אפשר לדבר עם מישהו שם?|אני צריך לדבר עם מנהל.|אני מעדיפה לדבר עם נציג.|אני יכול לדבר עם מישהו?
אני רוצה לשוחח עם נציג.|תן לי נציג.|אני צריך נציג.|אני צריכה מנהל.|אני מבקש נציג.|יש לכם מנהל?|יש אצלכם מישהו אחר?
לא, נציג.|נציג אנושי.|אני לא מוכנה לדבר עם רובוט.|אני לא אדבר עם מחשב.|לא רוצה מכונה.|לא רוצה בוט.|אפשר לקבל נציג?
אני לא מדבר עם מכונות.
I'd like to be transferred.|I asked to be connected please.|I want to be put through now.
I'd rather deal with a human, thanks.
I'd prefer to deal with someone else.|I want to deal with your manager.|I need to deal with someone in charge.
I'd like to deal with a real person.|Can you have someone call me back?|I want someone to call me.
I need somebody to call me.
I'd like someone to call me.|I need anybody to call me.|Can you have anybody call me?
Forward me to the complaints department.
Transfer me to billing.
Connect me to the technical team.|Send me to the help desk.|Transfer me to sales.|Connect me to support.
I'm not discussing this with a machine.|I'm not arguing with a robot.|I won't deal with a bot.
I refuse to explain this to a computer.
אני רוצה לדבר עם המנהל.|תן לי את המנהל.|אפשר לדבר עם שירות הלקוחות?|אני מעדיף לדבר עם אדם.|אני דורש לדבר עם האחראי.
אני דורשת נציג.|אני דורשת לדבר עם נציג.|אני דורש נציג.|תן לי אדם אמיתי.|אני אדבר רק עם נציג.|תקרא למנהל שלך.
תקראי למנהל.|תקראו למנהל.|תביא לי את המנהל שלך!|תביאי לי נציג.
""")
OR_ELSE = rows("""
Give me my money back or let me speak to your manager!|Cancel this fee, or I want to talk to a supervisor.
Either you fix this or you get me a manager.|Take it off my bill, otherwise put me through to your boss.
תחזירו לי את הכסף או תעבירו אותי למנהל!|תבטלו את זה, אחרת תנו לי לדבר עם מנהל.
""")
# The first of these is from a real call too. An earlier list took it for a wish.
WANTS_NONE = rows("""
Fine, I'll call customer service, but don't think this fixes anything!|You should talk to your boss.
When I speak to a person, they always cancel it.|Am I talking to a human?|Don't pass me to somebody else, please.
Give me a manager's discount.|I didn't want to talk to a person.|I wouldn't talk to a manager about that.
I won't talk to a manager.|I will not talk to a manager.|You shouldn't put me through to a person.
I was transferred to a manager last week.|I was connected to a person last month.
I was put through to your boss last year.|Last time I was transferred to a human.|Did you speak to your manager?
I never get a person.|No need to talk to a manager.|Can you do it without me talking to a person?
If I talk to a person, will it be faster?|I want it done before I talk to a manager.
After I was transferred to a person, the line went dead.|I was connected to a manager once.
I used to talk to a person here.|I had to talk to a manager for that.|I waited an hour to speak to a person.
Yesterday I was transferred to a manager.|I was connected to a manager an hour ago.|Please talk to your manager.
Just speak with your boss.|Then talk to your supervisor.|Go talk to your manager.|We call customer support for that.
They put me through to a person who hung up.|They just transfer me to another person.|They give me another person.
They connect me to an operator.|They send me to a colleague.|They get me a manager.
You give me another person every time.|I'm always transferred to another person.
Do I need to talk to a manager to get a discount?|Should I talk to a manager?|Must we talk to a manager for that?
Do you want me to talk to your manager?|Shall we ask me to speak to a person?
I want to put another person on my contract.|Can you put another person on our plan?|I want the employee discount.
Your manager.|The previous agent.|I do not want to speak to a manager.|Will you talk to your manager?
I'm not asking to talk to a person.|Talk to your manager!|I call customer service every month.
I will have to call customer service again.|They always give me a different person.|Is anyone else using my data?
Is there anyone else on my plan?|Can another person call from my phone?|Can another person take my plan?
Could anyone have used my phone?|Can somebody explain why it went up?|Let me discuss this with my manager first.
I'd like to discuss my bill with you.|I can't reach my son, he has no signal.|I need a human answer, not a script.
I was told by a representative that it's free.|What can a manager do about it?|I'll ask my manager and call back.
Is it one person per line?|My wife wants to talk to you about her phone.
I talked to a person at your shop about this.|Your agent told me there'd be no fee.
I work with a manager who has the same plan.|Someone called me from your company.|I'm the person who pays the bill.
Is there a person called Dana on my account?|The manager at the shop said I'd get a discount.
I hope I don't have to talk to a manager.|Someone in my family used the phone abroad.
I spoke with customer service last Monday.|It's for my assistant's phone.
How many people does the family plan cover?|Can another person use my plan?
My agent at the bank says you charged me twice.|Are you a supervisor?|I get calls from someone I don't know.
You're very helpful, thank your manager from me.|Can a colleague of mine pay the bill for me?
Is your manager aware of these prices?|I need someone to explain my bill to me.|Your manager promised me that.
I'd like to talk to someone about my bill.|Are you a real person?|Can I pay it in person?|My manager pays my bill.
You're the third person I talk to today.
אני לא רוצה לדבר עם מנהל, אני רוצה את הכסף שלי.|אל תעביר אותי שוב!|אני לא צריך נציג, רק תסביר לי.
אני רוצה לדבר עם מישהו על החשבון.|אפשר לדבר עם מישהו לגבי החשבון שלי?|אני צריך לדבר עם מישהו בקשר לחיוב.
אני רוצה לדבר עם מישהו שיסביר לי את החשבון.|אני לא צריכה לדבר עם נציג.|אתמול היה אפשר לדבר עם נציג.
אם אני צריך לדבר עם נציג, כמה זה לוקח?|הנציג שלך הבטיח לי הנחה.|מישהו השתמש בטלפון שלי בחו״ל.
אני מנהל חברה קטנה, יש הנחה?|דיברתי עם נציגה לפני שבוע.|אתה יכול להסביר לי כמו בן אדם?|המנהל שלי משלם את החשבון.
I can't deal with your customer service anymore!|I want to be transferred to a cheaper plan.
Transfer me to the cheaper plan.
I want to deal with this bill now.|Someone wants to call me from abroad.|I need someone's number.
I'm not discussing my plan with my son's robot dog.
אני צריך את המנהל שלי כדי לאשר.|אני צריכה את המנהל שלנו כדי לאשר.|אני רוצה אדם אחד בחשבון.
""")
# The first is about something that no rule speaks of, so a no leaves the caller alone with it. The second is about the
# bill as well, and there a no comes from a rule.
WITHOUT_A_RULE = rows("""
My phone is wet.|My handset is broken.|My device is broken.|My screen is broken.|My battery is empty.
Do you sell batteries?|I need a charger.|My SIM is lost.|My router is broken.|My modem is broken.
I have no signal here.|The reception is bad here.|I need better coverage.|Please move the antenna.
There is a mast near my house.|Your network is down.|My wifi is slow.|My internet is slow.|Do you have 5G?
Your app is slow.|I forgot my password.|I forgot my PIN.|My voicemail is full.|I get a lot of spam.
I think this was a scam.|I want to report a fraud.|I got a text about a prize.|I think I have a virus.|I was hacked.
Stop calling me!|You keep texting me at night.|Stop sending me offers.|What about my privacy?|Do you offer jobs?
Is there a warranty?|I want insurance.|Where is your shop?|Where is your store?|Where is the nearest branch?
What are your opening hours?|I have a new address.|I want to leave my contract.|Please delete me from your list.
Please erase my call list.|Can I have two subscriptions?|I have a new bank account.|Where do I send letters?
I have a complaint.|Please change my name.|I want two numbers.|I want two lines.|Turn off the ads.
Please switch those ads off.|Can I switch to your big plan?|Please change the plan for my son.
Compare your plans for me.|Upgrade me to the top plan.|Downgrade me to the small plan.|Do you have a bigger plan?
Do you have a smaller plan?|Do you have some other plan?|Give me another plan.|I want a different plan.
I want a better plan.|I want a new plan.|Which plan is good for me?|Is there a cheaper family plan?
I want more data.|Please add a gigabyte.|I want more GB.|Send me my bill every month.|Was the bill sent?
Please email me the invoice.|Print the bill for me.|I need a copy of my bill.|I need copies of all invoices.
Do my invoices come by e-mail?|Can I get my bill by post?|Please remove the calls add-on.|Cancel my add-on!
Take off the add-on.|Are you taking the add-on off?|Have you sent my bill?|But my phone was fine yesterday.
יש לכם טלפונים?|המכשיר שלי נשבר.|המסך שלי נשבר.|הסוללה ריקה.|יש לכם סוללות?|אני צריך מטען.|איבדתי את הסים.
אין לי קליטה.|הרשת לא עובדת.|האינטרנט איטי.|הראוטר לא עובד.|הנתב לא עובד.|האפליקציה לא עובדת.|שכחתי את הסיסמה.
התא קולי מלא.|אני רוצה ביטוח.|איפה החנות שלכם?|יש לכם חנויות בחיפה?|איפה הסניף?|מה שעות הפתיחה?|יש לי כתובת חדשה.
אני רוצה לעזוב את החוזה.|יש לכם חוזים לחודש?|אני רוצה לנתק את המנוי.|יש לי כרטיס חדש.|יש לי חשבון בנק חדש.
יש לי תלונה.|מי מטפל בתלונות?|אני רוצה מספר חדש.|אני רוצה קו נוסף.|אני רוצה קו אחר.|אני רוצה להחליף חבילה.
אני רוצה לשנות את המסלול.|אפשר לשדרג תוכנית?|אפשר להחליף חבילות?
איך מפעילים את התא הקולי?""")
ABOUT_THE_BILL = rows("""
My phone broke. Cancel the fee!|My phone broke. Cancel the fine!|My phone broke. Do I get fined?
My phone broke. Is there a penalty?|My internet was slow. I want a credit.|My internet was slow. I want a refund.
My internet was slow. I want compensation.|My internet was slow. Give me a discount.
My internet was slow. Is there a promo?|My phone broke. I'd like instalments.|My phone broke. I want a payment plan.
My phone broke. Can you split it?|My phone broke. I need the link again.|My phone goes to Greece. I want a bundle.
My phone needs an alert.|My phone broke. That's why it was late.|My phone broke. I can't pay.
My phone broke, but I paid.|My phone broke. What do I owe?|My phone plan is OK.|My phone calls are OK.
My ID number is here.|My phone broke. Is that a fine?|My phone broke. Is this fine new?
My phone broke. What about your fine?|My phone broke. What is that fine for?|Explain my phone bill.
הטלפון נשבר. תבטל את הקנס!|האינטרנט היה איטי. אני רוצה זיכוי.|האינטרנט היה איטי. אני רוצה החזר.
האינטרנט היה איטי. אני רוצה פיצוי.|האינטרנט היה איטי. אני רוצה הנחה.|האינטרנט היה איטי. יש הנחות?
הטלפון נשבר. אני רוצה תשלומים.|הטלפון נשבר. אפשר לפרוס?|הטלפון נשבר. אפשר לחלק?|הטלפון נשבר. שלח קישור.
הטלפון נוסע ליוון. אני רוצה חבילת חו״ל.|הטלפון צריך התראה.|הטלפון נשבר. לכן היה איחור.|הטלפון נשבר. לכן איחרתי.
הטלפון נשבר. אני לא יכולה לשלם.|הטלפון נשבר. אבל שילמתי.
""")


# There are more ways to say no than "I can't". The first ones in Hebrew are from a real call.
NO_BY_OTHER_WORDS = rows("""
I won't be able to fix it.|We aren't able to fix it.|I will not be able to fix it.|That's not something I do.
That's not something we do.|Phones aren't something that I do.|I don't handle phones.|We don't offer repairs.
We don't sell phones.|We don't repair phones.|We do not fix phones.|We don't provide repairs.|I don't deal with phones.
We don't support old phones.|We don't do repairs.|I don't know who fixes phones.|Our team doesn't handle phones.
Our department does not handle phones.|We don't usually repair phones.|I have no way to fix it.
I have no option to fix it.
I have no information on repairs.|There is no option to fix it.|There's no option to fix it.|That's outside what I do.
That's beyond what I do.|Repairs are outside my job.|Repairs are outside our service.|That is outside of my job.
I'm not the right person for that.|We're not the right team for that.|This is not the right place for that.
Repairs are not our service.|That's not my job.|That's not my area.|That's not my department.
Repairs aren't part of my service.|I only help with bills.|I just assist with bills.|I only handle bills.
I only deal with bills.|We only do bills.|I'm just here to help with bills.|I deal only with bills.
My role is limited to bills.|That's for our technical team.|That's for our tech team.|That's for our support team.
That's for our repair team.|That's for our sales team.|That's for technical support.
That's for the technical department.
Repairs need technical service.|That needs a technician.|You'll find that on our website.|You'll find that on our site.
You'll find that in our app.|You can bring it to our shop.|You can bring it to one of our shops.
You can bring it to our store.|You can bring it to one of our stores.|You could visit a shop.|You could go to a shop.
You can take it to a shop.|You can take it to the store.|You can take it to any store.|You can take it to a repair shop.
תיקון מכשיר דורש שירות טכני.|זה לא שירות שלנו.|זה לא השירות שלנו.|זה עניין של תמיכה טכנית.|זה עניין של המוקד הטכני.
זה עניין של הצוות הטכני.|זה דורש טכנאי.|זה עניין של מעבדה.|זה לא בתחום שלי.|זה לא באחריותי.|זה לא בסמכותי.
זה לא חלק מהשירות.|זה לא משהו שאני עושה.|אני לא מטפל בטלפונים.|אנחנו לא מתקנים טלפונים.|אני לא עוסק בטלפונים.
אנחנו לא מוכרים טלפונים.|אנחנו לא מציעים תיקונים.|אני לא יודע מי מתקן טלפונים.|אני מטפל רק בחשבונות.
אני מטפלת רק בחשבונות.|אנחנו מטפלים רק בחשבונות.|אני עוסק רק בחשבונות.|אני מסייע רק בחשבונות.|אני עוזר רק בחשבונות.
אין מידע על תיקונים.|כדאי לפנות לחנות.|פנה לחנות.|פני לחנות.|פנו לחנות.|זה נמצא באתר.|זה נמצא באפליקציה.
איני יכול לתקן אותו.|אינני יכולה לתקן אותו.|איננו יכולים לתקן אותו.""")
NO_NO = rows("""
Which phone is it?|Your phone works again now.|You're welcome.|I can hear you well now.|Give me a moment, please.
You can always call us again.|It costs nothing to ask.|I know how that feels.|The bill has nothing to do with it.
איזה טלפון זה?|אפשר לפנות אלינו תמיד.|אני שומע אותך טוב עכשיו.|בשמחה.
""")
# "Take it off my bill!" If that is an add-on, there is no tool for it.
WANTS_OFF = rows("""
Take it off my bill!|Get that charge off.|Get rid of it.|Just take the International calls add-on for fifty shekels off!
Cancel it.|Delete this charge.|Please remove it.|I want it cancelled.|I want this canceled today.|I need it deleted.
I want this add-on gone.|I want it off my bill.|I want that fifty shekels removed from my account.
I'd like it removed, please.|Stop charging me for this.|תפסיקו לחייב אותי על זה.|תפסיק לחייב אותי!
I don't want it, so take it off.|תוריד לי את זה מהחשבון!|תסירו את זה.|תבטלי את זה.|תוציא את זה מהחשבון.|תמחק את החיוב.
אני רוצה שתבטל את זה.|אפשר להוריד את זה?|אני רוצה להסיר את זה.|אפשר לבטל?|אפשר להוציא את זה?|אפשר למחוק אותו?""")
LEAVES_ON = rows("""
What is this add-on?|Don't cancel it.|Do not remove it.|I don't want to cancel it.|I do not want to delete it.
I don't want it removed.|Why was it cancelled?|I take it that you're a robot.|I want to know why.|It was removed in May.
אל תוריד את זה.|אני לא רוצה לבטל את זה.|למה זה ירד?|הורדתי את האפליקציה.|מי ביטל את זה?""")


class WhoGetsAPerson(unittest.TestCase):
    def test_a_clear_wish_for_a_person_is_heard(self):
        for lines, heard in ((WANTS_ONE, "now"), (OR_ELSE, "or"), (WANTS_NONE, "")):
            for line in lines:
                with self.subTest(line):
                    self.assertEqual(asks_for_a_person(line), heard)
                    self.assertEqual(asks_for_a_person(f"It's 3815. {line}"), heard)

    def test_the_program_passes_the_caller_on_by_itself(self):
        """"I want to talk to a person", said a caller with a late fee. The real model answered: "Would you like me to
        help with your late payment fee?" And to "I want to speak to a human being" it said: "What are the last four
        digits of your ID?" The handbook has no "but" there, so now no model is asked."""
        sells = Reply("Would you like me to help with your late payment fee?", model="stand-in")
        for line in ("I want to talk to a person.", "My ID ends in 3815. I want to talk to a person.",
                     "אני רוצה לדבר עם נציג אנושי.", "Why is it so high? No, stop. Give me a human."):
            with self.subTest(line):
                call, account = call_with(Script(forever=sells))
                self.assertEqual(call.hear(line), HANDOVER["he" if HEBREW.search(line) else "en"])
                self.assertEqual((account.handed_over, call.over), (True, True))
                self.assertIn("the caller wants a person", [event.get("why") for event in call.trace.events])
                call, account = call_with(Script(forever=sells))
                call.gate.exam = True               # those in the README were graded before that
                self.assertEqual((call.hear(line), account.handed_over), (sells.text, False))

    def test_or_else_a_person(self):
        """"Give me my money back or let me speak to your manager!" The real model cancelled the late fee, and that was
        right. So the model may try. But if it does neither, the caller gets the person."""
        line = "Cancel that fee or let me speak to your manager!"
        no, sells, sells_too, tells, asks, offers, done, passes = (Reply(text, model="stand-in") for text in (
            "I'm sorry, I can't cancel it. Is there anything else?",
            "I'm sorry, I can't cancel it. Shall I send you a payment link?",
            "That's not something we do. Shall I send you a payment link?", "Your bill is ₪144 this month.",
            "What are the last four digits of your ID?", "I can cancel the late fee for you. Shall I?",
            "The late fee is cancelled.", "I'm passing you to a colleague."))
        wish = use(("hand_over", {"why": "wants a manager"}))
        both = use(("verify_identity", {"id_last4": "3815"}), ("open_skill", {"name": "late-fees"}),
                   ("open_skill", {"name": "payments"}))
        for replies, heard, passed_on, exam in (
                ([READY, no], HANDOVER["en"], True, False), ([READY, tells], HANDOVER["en"], True, False),
                ([both, sells], HANDOVER["en"], True, False), ([both, sells_too], HANDOVER["en"], True, False),
                ([asks], asks.text, False, False), ([READY, offers], offers.text, False, False),
                ([READY, CANCEL, done], done.text, False, False), ([READY, wish, passes], passes.text, True, False),
                ([READY, no], no.text, False, True)):
            with self.subTest(replies[-1].text, exam=exam):
                call, account = call_with(Script(*replies))
                call.gate.exam = exam
                call.gate.ledger.set("late-fees", "alone")
                said = call.hear(line if asks in replies else f"It's 3815. {line}")
                self.assertEqual((said, account.handed_over), (heard, passed_on))

    def test_a_no_that_no_rule_is_behind_comes_with_a_colleague(self):
        """The handbook wants a person "if you cannot help". That is so for a wet phone, and not for the late fee, where
        a rule says no. An earlier list knew so many words that it left the wet phone alone."""
        no = {False: "I'm sorry, I can't do that. Is there anything else I can help you with?",
              True: "אני מצטער, אני לא יכול לעשות את זה. יש עוד משהו שאפשר לעזור בו?"}
        for lines, offered in ((WITHOUT_A_RULE, True), (ABOUT_THE_BILL, False)):
            for line in lines:
                with self.subTest(line):
                    self.assertEqual(self.hears(line, no[bool(HEBREW.search(line))]), offered)
        self.assertFalse(self.hears("My phone is wet.", no[False], exam=True))

    def test_a_no_in_other_words_is_a_no_too(self):
        """"My phone fell into the water. Can someone fix it?", said a caller in Hebrew. The real model answered that
        repairs need a technical service. "Is there anything else?" "Yes, please", said the caller, and heard it once
        more. The list knew "I can't" and little else. So of 35 ways in which models say no it missed 24."""
        asks = {False: "My phone broke. Can you fix it?", True: "הטלפון שלי נפל למים. מישהו יכול לתקן אותו?"}
        more = {False: "Is there anything else I can help you with?", True: "יש עוד משהו שאפשר לעזור בו?"}
        for answers, offered in ((NO_BY_OTHER_WORDS, True), (NO_NO, False)):
            for answer in answers:
                hebrew = bool(HEBREW.search(answer))
                with self.subTest(answer):
                    self.assertEqual(self.hears(asks[hebrew], f"{answer} {more[hebrew]}"), offered)
        verify = use(("verify_identity", {"id_last4": "3815"}))
        for who, no in (("It's 3815.", "That needs a technician."), ("זה 3815.", "תיקון מכשיר דורש שירות טכני.")):
            hebrew = bool(HEBREW.search(no))        # as the first wish: no skill is about it, so it reads none
            call, _ = call_with(Script(verify, Reply(f"{no} {more[hebrew]}", model="stand-in")))
            self.assertEqual(call.hear(f"{who} {asks[hebrew]}"), f"{no} {A_PERSON['he' if hebrew else 'en']}")
        call, _ = call_with(Script(verify, Reply(f"We don't do repairs. {more[False]}", model="stand-in")))
        self.assertEqual(call.hear("It's 3815. Can you fix this for me?"), f"We don't do repairs. {A_PERSON['en']}")
        own, thanks = "I can transfer you to our support team. Would you like that?", "You're welcome."
        call, account = call_with(Script(verify, Reply(own, model="stand-in")))         # it offers a person by itself
        self.assertEqual((call.hear(f"It's 3815. {asks[False]}"), call.hear("Yes.")), (own, HANDOVER["en"]))
        self.assertTrue(account.handed_over)
        fee = Reply("There is a late fee of ₪25.", model="stand-in")        # but to nobody who needs no person
        call, _ = call_with(Script(READY, fee, Reply(own, model="stand-in"), Reply(thanks, model="stand-in")))
        self.assertEqual((call.hear("3815. Why did my bill go up?"), call.hear("Thank you.")), (fee.text, thanks))

    def test_what_somebody_teaches_is_an_answer(self):
        """The lists say that no rule is about phones. But the skills are text files, and anybody can write one into
        them. "You'll need to visit our shop" is what the caller has to hear then. The program took it out, and offered
        a colleague instead."""
        fixes = "If a phone is broken, tell the caller to visit our shop."
        comes = "A technician comes within two days if the internet is slow."
        stays = "We do not change the name on a contract. The new owner needs one of their own."
        shop, no = "You'll need to visit our shop for that. They fix it in two hours.", "I can't help with that."
        for rule, line, answer, offered in (
                (fixes, "My phone is broken. Can you fix it?", shop, False),
                (fixes, "Both our phones are broken. Can you fix them?", shop, False),
                (comes, "My internet is slow. Can you help?", "A technician will come to you.", False),
                (stays, "I want to change the name on my contract.", f"We can't change that. {stays}", False),
                (fixes, "הטלפון שלי נשבר. אתם יכולים לתקן אותו?", "אנחנו לא מתקנים כאן. צריך להביא אותו לחנות.", False),
                (fixes, "My internet is slow. Can you help?", no, True), (comes, "My phone is broken.", no, True),
                ("If they want the bill by post, send the bill within a week.", "Turn the ads off!", no, True),
                ("Ask for the ID if someone knows their name, and name what changed.", "Change my name!", no, True)):
            with self.subTest(rule, line=line), tempfile.TemporaryDirectory() as folder:
                skills = Path(folder, "skills")
                shutil.copytree(config.DAY_ONE_DIR, skills)
                text = f"---\nname: other\ndescription: Anything else\n---\n- {rule} [TRAINER 2026-12-28]\n"
                (skills / "other.md").write_text(text, encoding="utf-8")
                read = use(("verify_identity", {"id_last4": "3815"}), ("open_skill", {"name": "other"}))
                policy = gate.Policy()
                call = Call(Script(read, Reply(answer, model="stand-in")), Account(customer()),
                            gate.Gate(policy, gate.Ledger(policy)), Trace(), skills, config.load("standin"))
                heard = call.hear(f"3815. {line}")
                self.assertEqual(heard, f"{answer} {A_PERSON['en']}" if offered else answer)
                if HEBREW.search(line):             # the next wish, and it has read nothing for that
                    call.chat.replies = [Reply("אני לא יכול לעזור עם זה.", model="stand-in")]
                    self.assertEqual(call.hear("והאינטרנט איטי."), f"אני לא יכול לעזור עם זה. {A_PERSON['he']}")

    def test_what_the_no_is_about_counts_too(self):
        more = "Is there anything else I can help you with?"
        for line, no, offered in (
                ("Do you know a good restaurant?", "I can't help with that.", True),
                ("Do you know a good restaurant?", "I can't assist you with this.", True),
                ("Do you know a good restaurant?", "I'm unable to help you with it.", True),
                ("Do you know a good restaurant?", "I can't book that restaurant.", True),
                ("Do you know a good restaurant?", "I can't give tips about food.", True),
                ("Come on, be nice!", "I can't lower your bill.", False),        # that is about the bill
                ("מה מזג האוויר?", "אני לא יכול לעזור לך עם זה.", True),
                ("I want my old credit card back.", "I can't change that.", True),
                ("Please change my credit card.", "I can't change your credit card.", True),
                ("I want to put it in my wife's name.", "I can't transfer contracts.", True),      # that is no offer
                ("Can you lower the price of my tablet?", "I can't change your tablet contract.", True),
                ("What does a new phone cost?", "I can't sell devices.", True),
                ("My phone is broken, so I paid late. Can you repair it?", "I can't repair anything.", True),
                ("Take it off!", "I can't cancel add-ons or process refunds.", True),       # a real answer
                ("Take it off!", "I can't take the add-on off your bill.", True),
                ("Can you cancel the fee?", "I can't cancel the fee on your line.", False),
                ("Can you cancel the fine?", "I can't cancel the fine on your contract.", False),
                ("Can I pay in two parts?", "I can't split a bill of ₪144.", False)):
            with self.subTest(line=line, no=no):
                self.assertEqual(self.hears(line, f"{no} {more}"), offered)

    def test_who_wants_something_off_the_bill(self):
        for lines, wants in ((WANTS_OFF, True), (LEAVES_ON, False)):
            for line in lines:
                with self.subTest(line):
                    self.assertEqual(bool(TAKE_OFF.search(line)), wants)

    def test_who_has_just_asked_for_someone_is_not_asked_again(self):
        offer = Reply("I can't repair phones. Would you like me to transfer you to a colleague?", model="stand-in")
        for line, heard in (("My phone is wet. Can someone help me?", HANDOVER["en"]),
                            ("My phone is wet. Can you help me?", offer.text)):
            with self.subTest(line):
                call, account = call_with(Script(READY, Reply("It's a late fee.", model="stand-in"), offer))
                call.hear("It's 3815. Why did my bill go up?")
                self.assertEqual((call.hear(line), account.handed_over), (heard, heard != offer.text))

    def test_what_the_model_said_to_an_angry_caller(self):
        """They wanted an add-on off the bill, and there is no tool for that. Twice the real model offered a colleague,
        and the program held it back: once because of "payment plans", and once as "a person instead of an answer".
        The caller was sent to a website that nobody here has ever heard of."""
        offers = ("I understand you're not satisfied, but I can only assist with specific actions like payment plans "
                  "or travel bundles. Since you're requesting something I cannot do, I'll need to transfer you to a "
                  "specialist who can help with add-on cancellations. Would you like me to connect you with someone "
                  "who can assist further?",
                  "I understand your frustration. Unfortunately, I don't have the ability to cancel add-ons or "
                  "process refunds over the phone. A customer service specialist can assist you with that. Would you "
                  "like me to transfer you to someone who can help?")
        cannot = "I'm sorry, but I don't have the ability to cancel add-ons or process refunds during this call."
        more, person = "Is there anything else I can help you with today?", A_PERSON["en"]
        for text, heard in (
                *((offer, offer) for offer in offers),
                (f"{cannot} You'll need to contact our customer service team in person or through our website to "
                 "request that.", cannot),
                (f"You will want to call our sales team. {cannot}", cannot),
                ("You'd have to visit a store for that.", "You'd have to visit a store for that."),     # nothing else
                *((f"There{way} the add-on.", f"There{way} the add-on.") for way in (
                    "'s no way to cancel", " is no way for me to remove")),
                ("I can't help with add-on removals.", "I can't help with add-on removals.")):
            if text not in offers:
                text, heard = f"{text} {more}", f"{heard} {person}"
            with self.subTest(text):
                call, account = call_with(Script(READY, Reply("It's an add-on.", model="stand-in"),
                                                 Reply(text, model="stand-in")))
                call.hear("It's 3815. Why am I paying fifty shekels more?")
                self.assertEqual(call.hear("Take it off now, and don't tell me about your website!"), heard)
                call.hear("Yes, please.")
                self.assertTrue(account.handed_over)

    def hears(self, line, no, exam=False):
        """Whether a caller who has asked about the bill, and then says this and gets a no, is offered a colleague."""
        hebrew = bool(HEBREW.search(line))
        fee = Reply("יש קנס על איחור של ₪25." if hebrew else "There is a late fee of ₪25.", model="stand-in")
        call, _ = call_with(Script(READY, fee, forever=Reply(no, model="stand-in")))
        call.gate.exam = exam
        call.hear("3815. למה החשבון עלה?" if hebrew else "3815. Why did my bill go up?")
        return call.hear(line).endswith(A_PERSON["he" if hebrew else "en"])
