"""Runtime GDScript patch rules for Blackout Roulette.

This module contains ONLY original Blackout Roulette mod code and minimal anchor
markers. At runtime, tools/pck_patcher.py extracts the original scripts from the
user's legally installed Buckshot Roulette.exe, applies these rules in memory,
and writes mods/buckshot_blackout.pck. Zero proprietary game scripts are stored
in this repository.
"""

from __future__ import annotations

import re

DEALER_FAM_BLOCK = '''# --- Blackout Roulette: Reactive Femme Soule (Fam) Dealer Replacement ---
const BLACKOUT_FAM_NAME_RU : String = "ФАММ"
const BLACKOUT_FAM_NAME_EN : String = "FAMM"

var blackout_fam_sprite : Sprite3D = null
var blackout_fam_mat : ShaderMaterial = null
var blackout_fam_light : OmniLight3D = null
var blackout_fam_home_pos : Vector3 = Vector3(20.25, 3.42, -0.48)
var blackout_fam_has_home : bool = false
var blackout_fam_last_depth_dim : float = 1.0
var blackout_fam_textures : Dictionary = {}
var blackout_fam_state : String = "idle"
var blackout_fam_reaction_left : float = 0.0
var blackout_fam_timer : float = 0.0
var blackout_fam_fps : float = 8.0
var blackout_fam_frames : int = 16
var blackout_prev_hp_opp : int = -1
var blackout_prev_hp_plr : int = -1
var blackout_seen_positive_hp : bool = false
var blackout_last_shot_actor : String = ""
var blackout_last_shot_ms : int = 0
var blackout_fam_voice_player : AudioStreamPlayer = null
var blackout_fam_last_line_ms : int = 0
var blackout_fam_last_line_event : String = ""
var blackout_fam_last_picked_line : Dictionary = {}
var blackout_fam_bags : Dictionary = {}

var blackout_fam_lines : Dictionary = {
\t"EN": {
\t\t"greet": [
\t\t\t"Awake already, darling? Last call isn't over yet~",
\t\t\t"Passing out won't let you leave Pandemonium, darling~",
\t\t\t"Out of liquor... switching to twelve-gauge, darling~",
\t\t\t"Welcome back to Pandemonium~ Ready for another round?",
\t\t\t"Reality hurts too much... stay here and play with me~",
\t\t\t"Head spinning? The defib will wake you right back up~",
\t\t\t"Let's have a drink together~ Well, with shells this time.",
\t\t\t"Hic~ Missed me, darling? I saved your seat at the bar!",
\t\t],
\t\t"aim": [
\t\t\t"Let's see what's waiting in the glass, darling~",
\t\t\t"Darling... come on... how about a little DEATH?",
\t\t\t"Something in mind? I'll play along with anything~",
\t\t],
\t\t"shoot_player": [
\t\t\t"Darling... how about a little DEATH?",
\t\t\t"Love me... to the very last drop~",
\t\t\t"Hold still, darling~ It'll numb the pain.",
\t\t\t"Look me in the eyes... forever and ever?",
\t\t\t"One sip of lead for me~ Bottoms up, darling!",
\t\t\t"To your health, darling~ Let's see if it burns!",
\t\t\t"Go on, take a shot with me~ Hehe~",
\t\t],
\t\t"shoot_player_sawed": [
\t\t\t"Double pour, darling~ All for you!",
\t\t\t"Top-shelf lead tonight! Bottoms up~",
\t\t\t"Strong stuff this round~ Try not to spill!",
\t\t\t"Made it extra strong, just how you like it~",
\t\t],
\t\t"shoot_self": [
\t\t\t"To be or not to be? Oh, to drink, obviously~",
\t\t\t"One for me~ Don't blink, darling!",
\t\t\t"The Demon's Share! Bottoms up~",
\t\t\t"Hope this one's a dud... or not~",
\t\t\t"I'll try anything once for you, darling~",
\t\t\t"Think I'm scared? I'm already tipsy~",
\t\t],
\t\t"hurt": [
\t\t\t"No one's ever done that to me before, darling~",
\t\t\t"Ahh... my head's spinning! You really are incredible~",
\t\t\t"Ghh... that burns so good! Pour me another?",
\t\t\t"Oof! Stronger than Pandemonium's finest... hic!",
\t\t\t"Heh... hit me again and I might fall for you harder~",
\t\t\t"Whoa... everything's tilting~ Nice shot, darling!",
\t\t\t"Kgh... okay, one point to you, darling~",
\t\t],
\t\t"dealer_self_live": [
\t\t\t"Pff—! Oops... poured myself the strong one~",
\t\t\t"Ghh... okay, maybe that wasn't a dud...",
\t\t\t"Hic... note to self, check the label first...",
\t\t\t"Whoaa... that went straight to my head~",
\t\t],
\t\t"dealer_meds_bad": [
\t\t\t"Blegh... definitely not top shelf... hic!",
\t\t\t"Ugh... bad batch... everything's spinning...",
\t\t\t"Ow! Remind me to throw that bottle out...",
\t\t],
\t\t"dealer_meds_good": [
\t\t\t"Ooh, sweet! That actually hit the spot~",
\t\t\t"Hehe, hair of the dog works wonders~",
\t\t\t"Mmm... good as new, darling!",
\t\t],
\t\t"smug": [
\t\t\t"Ha-ha! Bottoms up, darling!",
\t\t\t"What a thrilling round~ Ready for another?",
\t\t\t"That's my darling~ Come closer!",
\t\t],
\t\t"player_hit": [
\t\t\t"Ha-ha! Bottoms up, darling!",
\t\t\t"Now THAT'S a cocktail! Ready for another?",
\t\t\t"Your heart's racing... just for me, darling?~",
\t\t\t"Don't pass out yet—we're just getting closer~",
\t\t\t"Burn~ Hehe, feel the Demon's Share?",
\t\t\t"Oops~ Guess that round had extra kick!",
\t\t],
\t\t"player_self_live": [
\t\t\t"D-darling?! Trying to steal my thrill?",
\t\t\t"Whoa! You don't have to drink that fast~",
\t\t\t"Careful, darling! Dying's my treat, not yours~",
\t\t\t"Ooh... you like it rough? I'm into it~",
\t\t],
\t\t"player_meds_bad": [
\t\t\t"Careful with mystery pills, darling~",
\t\t\t"Ew, bad pour! Stick to my drinks next time~",
\t\t\t"Hic~ Looks like those went down rough!",
\t\t],
\t\t"player_low_hp": [
\t\t\t"Careful, darling~ One more drop and you're mine!",
\t\t\t"Almost out of candles, darling~ Stay with me!",
\t\t\t"Just one more sip and we're together forever~",
\t\t],
\t\t"player_defeat": [
\t\t\t"Surrender your life to me, darling~ Forever together!",
\t\t\t"Goodnight, darling~ Back to Pandemonium with me!",
\t\t\t"All mine now... let's drink the night away in Hell~",
\t\t\t"Hic~ You drank yourself right into my arms!",
\t\t],
\t\t"dealer_dodge": [
\t\t\t"Nothing in it! Darling, this one's a dud~",
\t\t\t"Heh, zero-proof! Still my turn~",
\t\t\t"Blank! Too weak to stop me, darling~",
\t\t\t"Aww, watered down~ I'll pour again!",
\t\t],
\t\t"player_blank_dealer": [
\t\t\t"A dud? Aww, you're too sweet to hurt me~",
\t\t\t"Nothing there! Going easy on me, darling?",
\t\t\t"Zero-proof! Thanks for the free pour~",
\t\t\t"Blank! Come on, give me the strong stuff~",
\t\t],
\t\t"player_blank_self": [
\t\t\t"Ooh, bold darling! Another round?",
\t\t\t"Nice dodge~ Getting braver, aren't we?",
\t\t\t"Empty! Your liver's lucky tonight~",
\t\t\t"Hehe, smooth! Keep drinking with me~",
\t\t],
\t\t"dealer_miss": [
\t\t\t"Tch, a dud! What a buzzkill...",
\t\t\t"Zero percent?! Ugh, boring—your turn~",
\t\t\t"Empty? Aww... fine, go ahead, darling...",
\t\t\t"Hmph, watered down~ Lucky sip for you!",
\t\t],
\t\t"player_grab": [
\t\t\t"Hmm? Something in mind, darling?",
\t\t\t"Sure, I'll play along with anything~",
\t\t\t"Picking me or you? Take your time~",
\t\t\t"Ooh, that look... you're getting excited~",
\t\t],
\t\t"nervous": [
\t\t\t"H-hey, darling... one more and I'm totally wasted...",
\t\t\t"W-wait, everything's spinning... be gentle...",
\t\t\t"Please be a dud... please be a dud...",
\t\t\t"If I spill here, you won't leave me... right?",
\t\t\t"Eek... my last candle's flickering...",
\t\t],
\t\t"cuffed": [
\t\t\t"Handcuffs? Sure, I'll play along with anything~",
\t\t\t"Ooh, bold, darling~ Just leave a hand to pour!",
\t\t\t"Locked down? You're making my heart flutter~",
\t\t\t"Wait, how am I supposed to clink glasses?!",
\t\t],
\t\t"cuff_break": [
\t\t\t"Free at last~ Missed me, darling?",
\t\t\t"Snap! Now it's my turn to serve~",
\t\t\t"Hehe, cuffs can't hold a goddess for long~",
\t\t],
\t\t"cuff_player": [
\t\t\t"Stay right there, darling~ Don't go anywhere!",
\t\t\t"All tied up~ You're mine for a whole turn!",
\t\t\t"No running back to reality just yet~",
\t\t],
\t\t"steal_item": [
\t\t\t"Ooh, what do you have here? Mine now~",
\t\t\t"Don't mind if I borrow a sip, darling~",
\t\t\t"Sharing is caring, right? I'll take that~",
\t\t],
\t\t"drink": [
\t\t\t"Cheers, darling~ Bit light for my taste, though...",
\t\t\t"Low ABV? Ugh, barely a buzz... <o<",
\t\t\t"Bottoms up~ Still weaker than Pandemonium!",
\t\t\t"Glug-glug~ Clearing out the dud pour!",
\t\t\t"The more we drink, the closer we get~ Marriage soon?",
\t\t],
\t\t"use_cigs": [
\t\t\t"A smoke between rounds? Feels cozy~",
\t\t\t"Ah... a little puff clears the dizziness~",
\t\t\t"Burn~ Hehe, just needed a breath, darling!",
\t\t\t"Puff... don't look at me like that, I'm fine~",
\t\t],
\t\t"use_meds": [
\t\t\t"Expired pills? My kind of cocktail~",
\t\t\t"Mystery dose! Here goes nothing, darling~",
\t\t\t"Heads I heal, tails I spin right out~",
\t\t],
\t\t"use_glass": [
\t\t\t"Ooh~ Peeking under the label, are we?",
\t\t\t"Let's see what's really in this glass~",
\t\t\t"Mmm... interesting pour...",
\t\t\t"Hehe... oh, I like what I see~",
\t\t],
\t\t"use_saw": [
\t\t\t"Sawing it short! Double shot coming right up~",
\t\t\t"Let's turn up the proof, darling!",
\t\t\t"Double trouble~ Just how I like it!",
\t\t],
\t\t"use_phone": [
\t\t\t"Ooh, a secret tip from the back room?",
\t\t\t"Hello? Hell's hotline, who's calling~",
\t\t\t"Shh~ Someone's whispering the recipe...",
\t\t],
\t\t"use_inverter": [
\t\t\t"Femme's Trick~ Let's swap the rules!",
\t\t\t"Flipping the pour! Hope you don't mind~",
\t\t\t"Who says a dud can't become a killer?",
\t\t\t"Time to break a rule or two, darling~",
\t\t],
\t\t"wire_cut": [
\t\t\t"No defibrillator to wake you now, darling~",
\t\t\t"Just you, me, and no second chances~",
\t\t],
\t\t"final_show_repeat": [
\t\t\t"Last call, darling~ Winner keeps the soul!",
\t\t\t"One final round in Pandemonium~ Ready?",
\t\t],
\t\t"no_space": [
\t\t\t"Table's full, darling~ No room for more!",
\t\t],
\t\t"defeat": [
\t\t\t"Losing, dying... doesn't matter if I'm with you...",
\t\t\t"No one's ever beaten me like that... you're incredible...",
\t\t\t"Hic... what a thrilling round... see you at the bar...",
\t\t\t"Love me... to the very last drop... darling...",
\t\t\t"Room's spinning... guess you win tonight, darling...",
\t\t],
\t},
\t"RU": {
\t\t"greet": [
\t\t\t"Очнулся, дорогуша? Бар ещё не закрыт~",
\t\t\t"Думал, вырубишься и сбежишь из Пандемониума?",
\t\t\t"Выпивка кончилась... переходим на двенадцатый калибр~",
\t\t\t"С возвращением в Пандемониум~ Ещё по одной?",
\t\t\t"В реальности так больно... оставайся тут со мной~",
\t\t\t"Голова кружится? Дефибриллятор быстро взбодрит~",
\t\t\t"Выпьем вместе~ Ну, в этот раз свинцом.",
\t\t\t"*ик*... соскучился, дорогуша? Я приберегла местечко!",
\t\t],
\t\t"aim": [
\t\t\t"Посмотрим, что там налито в патроннике~",
\t\t\t"Дорогуша... как насчёт капельки смерти?",
\t\t\t"Что-то задумал? Я согласна на любой расклад~",
\t\t],
\t\t"shoot_player": [
\t\t\t"Дорогуша... как насчёт капельки смерти?",
\t\t\t"Люби меня... до последней капли~",
\t\t\t"Не дёргайся, милый~ Так будет не больно.",
\t\t\t"Смотри мне в глаза... навеки вместе?",
\t\t\t"Ещё глоточек свинца — до дна, дорогуша~",
\t\t\t"За твоё здоровье, любимый~ Проверим, жжёт ли!",
\t\t\t"Один глоток дроби — и всё пройдёт, хи-хи~",
\t\t],
\t\t"shoot_player_sawed": [
\t\t\t"Двойная порция, дорогуша~ Только для тебя!",
\t\t\t"Сегодня покрепче! Пей до дна, любимый~",
\t\t\t"Ууу, крепкий заряд~ Попробуй не расплескать!",
\t\t\t"Сделала пожёстче — как ты любишь, милый~",
\t\t],
\t\t"shoot_self": [
\t\t\t"Быть или не быть? Конечно же, пить~",
\t\t\t"Одна для меня~ Не моргай, дорогуша!",
\t\t\t"Доля демоницы! За нас, любимый~",
\t\t\t"Ставлю на пустышку... ну или как выйдет~",
\t\t\t"Ради тебя рискну, дорогуша~",
\t\t\t"Думаешь, я боюсь? Мне и так весело~",
\t\t],
\t\t"hurt": [
\t\t\t"Кх... никто ещё так со мной не делал, дорогуша~",
\t\t\t"Аах... голова кругом! Ты и правда невероятный~",
\t\t\t"Уух... вот это обжигает! Налей ещё, любимый?",
\t\t\t"Ой!.. Крепче, чем в Пандемониуме... *ик*",
\t\t\t"Хе-хе... ещё так сделаешь — совсем влюблюсь~",
\t\t\t"Вау... всё плывёт~ Хороший выстрел, милый!",
\t\t\t"Хе-хе... ладно, один-ноль в твою пользу, дорогуша~",
\t\t],
\t\t"dealer_self_live": [
\t\t\t"Кх... упс... себе налила покрепче~",
\t\t\t"Ой-ой... кажется, это была не пустышка...",
\t\t\t"*ик*... надо было сначала глянуть этикетку...",
\t\t\t"Уух... прямо в голову дало~",
\t\t],
\t\t"dealer_meds_bad": [
\t\t\t"Тьфу... вот это отрава... *ик*",
\t\t\t"Угх... плохая партия... всё поплыло...",
\t\t\t"Ай! Надо было выкинуть эту баночку...",
\t\t],
\t\t"dealer_meds_good": [
\t\t\t"Ого! Сработало! Мне прямо полегчало~",
\t\t\t"Хи-хи, похмелилась от души~",
\t\t\t"Ммм... как новенькая, дорогуша!",
\t\t],
\t\t"smug": [
\t\t\t"Ха-ха! До дна, дорогуша!",
\t\t\t"Какой жаркий раунд~ Ещё по одной?",
\t\t\t"Вот так, милый~ Иди ближе!",
\t\t],
\t\t"player_hit": [
\t\t\t"Ха-ха! До дна, дорогуша!",
\t\t\t"Вот это коктейль! Ещё по одной, милый?",
\t\t\t"Сердечко так громко бьётся... это от меня?~",
\t\t\t"Только не отключайся — мы ведь только начали~",
\t\t\t"Жжёт? Хи-хи~ Почувствовал долю демоницы?",
\t\t\t"Упс~ Кажется, патрон был с лишним градусом!",
\t\t],
\t\t"player_self_live": [
\t\t\t"Д-дорогуша?! Зачем сам на себя?",
\t\t\t"Вау! Не надо пить так залпом, любимый~",
\t\t\t"Эй, полегче! Угощать смертью — моя работа~",
\t\t\t"Ого... любишь пожёстче? Мне нравится~",
\t\t],
\t\t"player_meds_bad": [
\t\t\t"Аккуратнее с просрочкой, дорогуша~",
\t\t\t"Фу, гадость! Лучше пей то, что я наливаю~",
\t\t\t"*ик*... кажется, не те таблетки попались!",
\t\t],
\t\t"player_low_hp": [
\t\t\t"Осторожнее, дорогуша~ Ещё капля — и ты мой!",
\t\t\t"Последняя свеча дрожит, милый~ Не уходи!",
\t\t\t"Ещё один глоток — и мы навеки вместе~",
\t\t],
\t\t"player_defeat": [
\t\t\t"Отдай мне свою жизнь, дорогуша~ Навеки вместе!",
\t\t\t"Спи спокойно, любимый~ Встретимся в Пандемониуме!",
\t\t\t"Теперь ты мой~ Повторим эту ночку в аду!",
\t\t\t"Хи-хи~ Допился прямо в мои объятия!",
\t\t],
\t\t"dealer_dodge": [
\t\t\t"Там пусто! Дорогуша, это пустышка~",
\t\t\t"Хе-хе, безалкогольный! Снова мой ход~",
\t\t\t"Холостой! Слишком слабо, милый~",
\t\t\t"Эх, разбавленный~ Наливаю ещё!",
\t\t],
\t\t"player_blank_dealer": [
\t\t\t"Пустышка? Ой, ты слишком нежный со мной~",
\t\t\t"Холостой! Пожалел меня, дорогуша?",
\t\t\t"Безалкогольный! Спасибо за бесплатный ход~",
\t\t\t"Пусто! Ну же, угости чем-нибудь покрепче~",
\t\t],
\t\t"player_blank_self": [
\t\t\t"Ого, смело, дорогуша! Ещё раунд?",
\t\t\t"Красиво увернулся~ Мне нравится твой азарт!",
\t\t\t"Пустышка! Прямо как вода проскочила~",
\t\t\t"Хи-хи, ловко! Давай продолжим~",
\t\t],
\t\t"dealer_miss": [
\t\t\t"Тц, пустышка! И никакого градуса...",
\t\t\t"Ноль процентов?! Скукота — ладно, твой ход~",
\t\t\t"Холостой? Эх... ну ладно, ходи, дорогуша...",
\t\t\t"Упс, разбавила~ Тебе повезло на этот раз!",
\t\t],
\t\t"player_grab": [
\t\t\t"Мм? Что-то задумал, дорогуша?",
\t\t\t"Я согласна на любой расклад~",
\t\t\t"В себя или в меня? Ну же, не томи~",
\t\t\t"Ууу, какой взгляд... мне уже жарко~",
\t\t],
\t\t"nervous": [
\t\t\t"С-стой, дорогуша... ещё одна — и я совсем в хлам...",
\t\t\t"П-подожди, всё кружится... полегче со мной...",
\t\t\t"Пусть будет пустышка... ну пожааалуйста...",
\t\t\t"Если я вырублюсь, ты ведь не уйдёшь?..",
\t\t\t"Ух... моя последняя свеча дрожит...",
\t\t],
\t\t"cuffed": [
\t\t\t"Наручники? Ого, люблю такие игры~",
\t\t\t"Ууу, какой смелый, дорогуша~ А наливать как?",
\t\t\t"Связал меня? Хи-хи, сердечко аж ёкнуло~",
\t\t\t"Эй, а чокаться-то мне теперь чем?!",
\t\t],
\t\t"cuff_break": [
\t\t\t"Свобода~ Скучал по мне, дорогуша?",
\t\t\t"Щёлк! Теперь моя очередь угощать~",
\t\t\t"Хи-хи, наручники богиню долго не удержат~",
\t\t],
\t\t"cuff_player": [
\t\t\t"Посиди смирно, дорогуша~ Никуда не уходи!",
\t\t\t"Теперь ты мой на целый ход~",
\t\t\t"Из бара так просто не сбежишь~",
\t\t],
\t\t"steal_item": [
\t\t\t"Ууу, что это тут у тебя? Забираю~",
\t\t\t"Не против, если я одолжу разок, дорогуша?",
\t\t\t"Поделишься с любимой богиней? Спасибо~",
\t\t],
\t\t"drink": [
\t\t\t"Кампай, дорогуша~ Жидковато, но пойдёт...",
\t\t\t"Слабенькое пивко... даже не берёт... <o<",
\t\t\t"До дна~ В Пандемониуме всё равно крепче!",
\t\t\t"Бульк-бульк~ Выливаем лишнюю пустышку!",
\t\t\t"Чем больше пьём, тем мы ближе~ Когда свадьба?",
\t\t],
\t\t"use_cigs": [
\t\t\t"Перекур между раундами? Уютненько~",
\t\t\t"Ах... затяжка чуть разгоняет туман в голове~",
\t\t\t"Огонь~ Хи-хи, люблю, когда дымно!",
\t\t\t"Фух... не смотри так, со мной всё в порядке~",
\t\t],
\t\t"use_meds": [
\t\t\t"Просрочка? Вот это уже мой любимый коктейль~",
\t\t\t"Пьём не глядя! За удачу, дорогуша~",
\t\t\t"Либо полегчает, либо совсем унесёт~",
\t\t],
\t\t"use_glass": [
\t\t\t"Мм~ Заглянем под этикетку?",
\t\t\t"Интересно, какой там градус...",
\t\t\t"Ууу... любопытный выбор~",
\t\t\t"Хи-хи... вот это мне нравится~",
\t\t],
\t\t"use_saw": [
\t\t\t"Подрежем стволик! Двойной шот на подходе~",
\t\t\t"Повышаем градус, дорогуша!",
\t\t\t"Двойная порция~ Как я люблю!",
\t\t],
\t\t"use_phone": [
\t\t\t"Ой, секретная подсказка из подсобки?",
\t\t\t"Алло? Горячая линия ада~",
\t\t\t"Тсс~ Мне тут нашептали порядок~",
\t\t],
\t\t"use_inverter": [
\t\t\t"Трюк Фамм~ Поменяем правила на ходу!",
\t\t\t"Подменяю градус! Ты ведь не против, милый?",
\t\t\t"Кто сказал, что пустышка не станет убойной?",
\t\t\t"Нарушим правила разок, дорогуша~",
\t\t],
\t\t"wire_cut": [
\t\t\t"Теперь без разрядов, дорогуша~ По-настоящему!",
\t\t\t"Только ты, я и никаких вторых шансов~",
\t\t],
\t\t"final_show_repeat": [
\t\t\t"Последний раунд, дорогуша~ Победителю душа!",
\t\t\t"Финальный шот в Пандемониуме~ Готов?",
\t\t],
\t\t"no_space": [
\t\t\t"Стол уже битком, дорогуша~ Места больше нет!",
\t\t],
\t\t"defeat": [
\t\t\t"Проиграть, упасть... лишь бы рядом с тобой...",
\t\t\t"Меня ещё никто так не делал... ты невероятный...",
\t\t\t"*ик*... жаркий был раунд... жду тебя в баре...",
\t\t\t"Люби меня... до последней капли... дорогуша...",
\t\t\t"Всё плывёт... ладно, сегодня твоя взяла, милый...",
\t\t],
\t},
\t"UA": {
\t\t"greet": ["Отямився, любий? Бар ще не зачинено~", "З поверненням до Пандемоніуму~", "Ще по одній — тільки тепер зі свинцем~"],
\t\t"aim": ["Дорогуша... як щодо краплі смерті?", "Люби мене... до останньої краплі~"],
\t\t"drink": ["Кампай~ У Пандемоніумі все одно міцніше!", "Слабеньке... ледь бере~"],
\t\t"use_cigs": ["Перекур між раундами? Затишно~", "Вогонь~ Хі-хі!"],
\t\t"use_meds": ["Прострочка? Мій улюблений коктейль~"],
\t\t"use_saw": ["Подвійна порція, дорогуша~"],
\t\t"smug": ["Ха-ха! До дна, любий!", "Який гарячий раунд~"],
\t\t"player_blank_self": ["Ого, сміливо, любий~ Ще раунд?"],
\t\t"player_defeat": ["Віддай мені життя, любий~ Навіки разом!"],
\t\t"hurt": ["Кха... ще ніхто так зі мною не робив~", "Ух... голова обертом! Ти неймовірний~"],
\t\t"dealer_self_live": ["Ой... здається, не пустишка... *ік*"],
\t\t"nervous": ["С-стривай, любий... все крутиться...", "Холостий, будь ласка, холостий..."],
\t\t"cuffed": ["Кайданки? Ого, я на все згодна~", "А наливати мені тепер як?!"],
\t\t"cuff_break": ["Свобода~ Скучив за мною, любий?"],
\t\t"defeat": ["Програти... байдуже, аби поруч із тобою...", "Люби мене... до останньої краплі..."],
\t},
\t"EE": {
\t\t"greet": ["Juba üleval, kullake? Baar pole veel kinni~", "Tere tagasi Pandemoniumi~"],
\t\t"aim": ["Kullake... kuidas oleks tilgakese surmaga?", "Armasta mind... viimse tilgani~"],
\t\t"drink": ["Terviseks~ Pandemoniumis on kangem!", "Nõrk... vaevu mõjub~"],
\t\t"use_cigs": ["Väike suits vahepeale? Mõnus~"],
\t\t"use_meds": ["Aegunud tabletid? Minu sorti kokteil~"],
\t\t"use_saw": ["Topeltkogus, kullake~"],
\t\t"smug": ["Haha! Põhjani, kullake!", "Nii põnev voor~"],
\t\t"player_blank_self": ["Ohhoo, julge kullake~ Veel üks ring?"],
\t\t"player_defeat": ["Anna oma elu mulle, kullake~ Igaveseks koos!"],
\t\t"hurt": ["Khh... keegi pole mulle nii teinud~", "Aah... pea käib ringi! Sa oled uskumatu~"],
\t\t"dealer_self_live": ["Ups... see polnudki paukpadrun..."],
\t\t"nervous": ["O-oota, kullake... kõik keerleb...", "Palun olgu tühi..."],
\t\t"cuffed": ["Käerauad? Ma mängin kõigega kaasa~", "Kuidas ma nüüd valan?!"],
\t\t"cuff_break": ["Vaba~ Igatsesid mind, kullake?"],
\t\t"defeat": ["Kaotada... ükskõik, kui olen sinuga...", "Armasta mind... viimse tilgani..."],
\t},
\t"ES LATAM": {
\t\t"greet": ["¿Ya despertaste, cariño? El bar sigue abierto~", "Bienvenido de vuelta a Pandemonium~"],
\t\t"aim": ["Cariño... ¿qué tal un poquito de MUERTE?", "Ámame... hasta la última gota~"],
\t\t"drink": ["¡Salud~ En Pandemonium pega más fuerte!", "Muy suave... ni me marea~"],
\t\t"use_cigs": ["Un cigarrito entre rondas~ Qué rico."],
\t\t"use_meds": ["¿Pastillas vencidas? ¡Mi cóctel favorito!"],
\t\t"use_saw": ["¡Trago doble para ti, cariño~"],
\t\t"smug": ["¡Jaja! ¡Fondo blanco, cariño!", "¡Qué ronda tan emocionante~"],
\t\t"player_blank_self": ["Oh, qué valiente, cariño~ ¿Otra ronda?"],
\t\t"player_defeat": ["Entrégame tu vida, cariño~ ¡Por siempre juntos!"],
\t\t"hurt": ["Agh... nadie me había hecho esto antes~", "Ahh... me da vueltas todo, ¡eres increíble~"],
\t\t"dealer_self_live": ["Ups... me serví el fuerte a mí misma~"],
\t\t"nervous": ["E-espera, cariño... todo gira...", "Que sea fogueo, por favor..."],
\t\t"cuffed": ["¿Esposas? Me apunto a cualquier juego~", "¿Y ahora cómo sirvo los tragos?!"],
\t\t"cuff_break": ["Libre~ ¿Me extrañaste, cariño?"],
\t\t"defeat": ["Perder... no importa si estoy contigo...", "Ámame... hasta la última gota..."],
\t},
\t"ES": {
\t\t"greet": ["¿Ya despierto, cariño? Aún no cerramos~", "Bienvenido de nuevo a Pandemonium~"],
\t\t"aim": ["Cariño... ¿qué tal un poco de MUERTE?", "Ámame... hasta la última gota~"],
\t\t"drink": ["¡Salud~ En Pandemonium son más fuertes!", "Flojito... apenas se nota~"],
\t\t"use_cigs": ["Un pitillo entre rondas~ Qué a gusto."],
\t\t"use_meds": ["¿Caducadas? ¡Mi cóctel favorito!"],
\t\t"use_saw": ["¡Chupito doble, cariño~"],
\t\t"smug": ["¡Jaja! ¡Hasta el fondo, cariño!", "¡Qué ronda tan intensa~"],
\t\t"player_blank_self": ["Oh, valiente, cariño~ ¿Otra ronda?"],
\t\t"player_defeat": ["Dame tu vida, cariño~ ¡Juntos para siempre!"],
\t\t"hurt": ["Agh... nadie me había hecho esto antes~", "Ahh... todo me da vueltas, ¡eres increíble~"],
\t\t"dealer_self_live": ["Uy... me he servido el fuerte~"],
\t\t"nervous": ["E-espera, cariño... me mareo...", "Que sea fogueo, por favor..."],
\t\t"cuffed": ["¿Esposas? Me apunto a cualquier juego~", "¿Cómo voy a servir ahora?!"],
\t\t"cuff_break": ["Libre~ ¿Me echaste de menos, cariño?"],
\t\t"defeat": ["Perder... da igual si estoy contigo...", "Ámame... hasta la última gota..."],
\t},
\t"FR": {
\t\t"greet": ["Déjà réveillé, chéri ? Le bar est encore ouvert~", "Re-bienvenue au Pandémonium~"],
\t\t"aim": ["Chéri... et si on goûtait un peu à la MORT ?", "Aime-moi... jusqu'à la dernière goutte~"],
\t\t"drink": ["Santé~ Au Pandémonium, c'est bien plus fort !", "Trop léger... à peine un frisson~"],
\t\t"use_cigs": ["Une clope entre deux tournées~"],
\t\t"use_meds": ["Périmés ? Mon cocktail préféré~"],
\t\t"use_saw": ["Double dose, chéri~"],
\t\t"smug": ["Haha ! Cul sec, chéri !", "Quelle tournée grisante~"],
\t\t"player_blank_self": ["Oh, courageux chéri~ Un autre verre ?"],
\t\t"player_defeat": ["Donne-moi ta vie, chéri~ Pour l'éternité !"],
\t\t"hurt": ["Khh... personne ne m'avait fait ça avant~", "Ahh... tout tourne ! Tu es incroyable~"],
\t\t"dealer_self_live": ["Oups... je me suis servi le plus fort~"],
\t\t"nervous": ["A-attends, chéri... tout tourne...", "Pourvu que ce soit à blanc..."],
\t\t"cuffed": ["Des menottes ? Je joue à tout, moi~", "Comment je fais pour servir ?!"],
\t\t"cuff_break": ["Libre~ Je t'ai manqué, chéri ?"],
\t\t"defeat": ["Perdre... peu importe si je suis avec toi...", "Aime-moi... jusqu'à la dernière goutte..."],
\t},
\t"IT": {
\t\t"greet": ["Già sveglio, tesoro? Il bar è ancora aperto~", "Bentornato al Pandemonio~"],
\t\t"aim": ["Tesoro... che ne dici di un po' di MORTE?", "Amami... fino all'ultima goccia~"],
\t\t"drink": ["Cin cin~ Al Pandemonio è molto più forte!", "Leggerina... non fa quasi effetto~"],
\t\t"use_cigs": ["Una sigaretta tra un giro e l'altro~"],
\t\t"use_meds": ["Scadute? Il mio cocktail preferito~"],
\t\t"use_saw": ["Shot doppio, tesoro~"],
\t\t"smug": ["Haha! Tutto d'un fiato, tesoro!", "Che giro elettrizzante~"],
\t\t"player_blank_self": ["Uh, coraggioso tesoro~ Un altro giro?"],
\t\t"player_defeat": ["Dammi la tua vita, tesoro~ Insieme per sempre!"],
\t\t"hurt": ["Kgh... nessuno me l'aveva mai fatto~", "Ahh... gira tutto! Sei incredibile~"],
\t\t"dealer_self_live": ["Ops... mi sono versata quello forte~"],
\t\t"nervous": ["A-aspetta, tesoro... gira tutto...", "Che sia a salve, ti prego..."],
\t\t"cuffed": ["Manette? Sto a qualsiasi gioco~", "E adesso come verso da bere?!"],
\t\t"cuff_break": ["Libera~ Ti sono mancata, tesoro?"],
\t\t"defeat": ["Perdere... non importa se sono con te...", "Amami... fino all'ultima goccia..."],
\t},
\t"JA": {
\t\t"greet": ["もう起きたの、ダーリン？ まだ閉店じゃないよぉ~", "パンデモニウムへおかえり、ダーリン~"],
\t\t"aim": ["ダーリン――ちょっとだけ、死のう？", "最後の一滴まで…わたしを愛してね~"],
\t\t"drink": ["乾杯~ パンデモニウムの方が強いけどね！", "度数ひくぅ…物足りないかも~"],
\t\t"use_cigs": ["合間の一服、落ち着くぅ~", "ふぅ…火遊びも好きだよぉ~"],
\t\t"use_meds": ["期限切れ？ わたし好みのカクテル~"],
\t\t"use_saw": ["ダブルショットだよ、ダーリン~"],
\t\t"smug": ["あはは！ 一気飲み、ダーリン！", "スリル満点だったね~ もう一杯いく？"],
\t\t"player_blank_self": ["おぉ、度胸あるねダーリン~ 次いく？"],
\t\t"player_defeat": ["命ごとわたしにちょうだい、ダーリン~ 永遠に一緒~"],
\t\t"hurt": ["こんなにメチャクチャにされたのはじめて…~", "あぁぁ…やっぱりあなたはステキなダーリン~"],
\t\t"dealer_self_live": ["うぷっ…自分の方に強いの入れちゃった…~"],
\t\t"nervous": ["ま、待ってダーリン…目が回るぅ…", "空砲でありますように…"],
\t\t"cuffed": ["手錠？ いいよぉ、どんなプレイでもしてあげる~", "これでどうしてお酒注ぐのぉ？！"],
\t\t"cuff_break": ["自由だよぉ~ 寂しかった、ダーリン？"],
\t\t"defeat": ["負けても落ちても…あなたと一緒ならいいの…", "最後の一滴まで…愛して、ダーリン…"],
\t},
\t"KO": {
\t\t"greet": ["벌써 깼어, 달링? 아직 영업 중이야~", "판데모니움에 다시 온 걸 환영해~"],
\t\t"aim": ["달링... 조금만 죽어볼래?", "마지막 한 방울까지... 날 사랑해줘~"],
\t\t"drink": ["건배~ 판데모니움 술이 더 독한데!", "도수가 너무 약해... 아쉽네~"],
\t\t"use_cigs": ["라운드 사이 한 대, 좋네~"],
\t\t"use_meds": ["유통기한 지난 약? 내 스타일 칵테일이야~"],
\t\t"use_saw": ["더블 샷이야, 달링~"],
\t\t"smug": ["하하! 원샷이야, 달링!", "짜릿한 라운드였어~"],
\t\t"player_blank_self": ["오, 대담하네 달링~ 한 판 더?"],
\t\t"player_defeat": ["내게 목숨을 줘, 달링~ 영원히 함께야!"],
\t\t"hurt": ["이런 건 처음이야, 달링~", "아아... 역시 넌 멋져, 달링~"],
\t\t"dealer_self_live": ["어머... 독한 걸 내 잔에 따랐네...~"],
\t\t"nervous": ["자, 잠깐만 달링... 빙빙 돌아...", "제발 공포탄이기를..."],
\t\t"cuffed": ["수갑? 좋아, 무슨 플레이든 어울려줄게~", "이걸로 술은 어떻게 따라?!"],
\t\t"cuff_break": ["풀렸다~ 보고 싶었어, 달링?"],
\t\t"defeat": ["져도 상관없어... 너랑 함께라면...", "마지막 한 방울까지... 사랑해, 달링..."],
\t},
\t"PL": {
\t\t"greet": ["Już wstałeś, kochanie? Bar wciąż otwarty~", "Witaj z powrotem w Pandemonium~"],
\t\t"aim": ["Kochanie... co powiesz na odrobinę ŚMIERCI?", "Kochaj mnie... do ostatniej kropli~"],
\t\t"drink": ["Na zdrowie~ W Pandemonium jest mocniejsze!", "Słabiutkie... ledwo czuć~"],
\t\t"use_cigs": ["Dymek między rundami? Przytulnie~"],
\t\t"use_meds": ["Przeterminowane? Mój ulubiony koktajl~"],
\t\t"use_saw": ["Podwójny szot, kochanie~"],
\t\t"smug": ["Haha! Do dna, kochanie!", "Co za ekscytująca runda~"],
\t\t"player_blank_self": ["Łoo, odważny jesteś~ Jeszcze runda?"],
\t\t"player_defeat": ["Oddaj mi życie, kochanie~ Na zawsze razem!"],
\t\t"hurt": ["Kgh... nikt mi tego wcześniej nie zrobił~", "Ahh... wszystko wiruje! Jesteś niesamowity~"],
\t\t"dealer_self_live": ["Ups... nalałam sobie za mocnego~"],
\t\t"nervous": ["Cz-czekaj, kochanie... kręci mi się...", "Oby to był ślepak..."],
\t\t"cuffed": ["Kajdanki? Zagram w każdą zabawę~", "Jak mam teraz polewać?!"],
\t\t"cuff_break": ["Wolna~ Tęskniłeś, kochanie?"],
\t\t"defeat": ["Przegrać... nieważne, jeśli jestem z tobą...", "Kochaj mnie... do ostatniej kropli..."],
\t},
\t"PT": {
\t\t"greet": ["Já acordaste, querido? O bar ainda não fechou~", "Bem-vindo de volta ao Pandemónio~"],
\t\t"aim": ["Querido... que tal um pouco de MORTE?", "Ama-me... até à última gota~"],
\t\t"drink": ["Saúde~ No Pandemónio é bem mais forte!", "Fraquinho... mal faz efeito~"],
\t\t"use_cigs": ["Um cigarro entre rondas~ Sabe bem."],
\t\t"use_meds": ["Fora de validade? O meu cocktail favorito~"],
\t\t"use_saw": ["Dose dupla, querido~"],
\t\t"smug": ["Haha! Tudo abaixo, querido!", "Que ronda emocionante~"],
\t\t"player_blank_self": ["Ui, corajoso~ Mais uma ronda?"],
\t\t"player_defeat": ["Entrega-me a vida, querido~ Juntos para sempre!"],
\t\t"hurt": ["Agh... ninguém me fez isto antes~", "Ahh... tudo gira! És incrível~"],
\t\t"dealer_self_live": ["Ups... servi o mais forte para mim~"],
\t\t"nervous": ["E-espera, querido... está tudo a rodar...", "Que seja vazio, por favor..."],
\t\t"cuffed": ["Algemas? Eu alinho em qualquer jogo~", "Como é que eu sirvo agora?!"],
\t\t"cuff_break": ["Livre~ Tiveste saudades, querido?"],
\t\t"defeat": ["Perder... não importa se estou contigo...", "Ama-me... até à última gota..."],
\t},
\t"BR": {
\t\t"greet": ["Já acordou, amor? O bar ainda tá aberto~", "Bem-vindo de volta ao Pandemônio~"],
\t\t"aim": ["Amor... que tal um pouquinho de MORTE?", "Me ama... até a última gota~"],
\t\t"drink": ["Saúde~ No Pandemônio é bem mais forte!", "Fraco demais... nem faz cócegas~"],
\t\t"use_cigs": ["Um cigarrinho entre rodadas~ Bom demais."],
\t\t"use_meds": ["Vencido? Meu drink favorito~"],
\t\t"use_saw": ["Dose dupla, amor~"],
\t\t"smug": ["Haha! Vira tudo, amor!", "Que rodada incrível~"],
\t\t"player_blank_self": ["Uau, corajoso~ Mais uma?"],
\t\t"player_defeat": ["Me dá sua vida, amor~ Juntos pra sempre!"],
\t\t"hurt": ["Agh... ninguém nunca fez isso comigo~", "Ahh... tá tudo girando! Você é incrível~"],
\t\t"dealer_self_live": ["Ops... servi a mais forte pra mim~"],
\t\t"nervous": ["E-espera, amor... tá tudo rodando...", "Tomara que seja festim..."],
\t\t"cuffed": ["Algemas? Eu topo qualquer brincadeira~", "Como é que eu sirvo agora?!"],
\t\t"cuff_break": ["Livre~ Sentiu saudade, amor?"],
\t\t"defeat": ["Perder... tanto faz se eu tô com você...", "Me ama... até a última gota..."],
\t},
\t"DE": {
\t\t"greet": ["Schon wach, Liebling? Die Bar ist noch offen~", "Willkommen zurück im Pandämonium~"],
\t\t"aim": ["Liebling... wie wär's mit ein wenig TOD?", "Lieb mich... bis zum letzten Tropfen~"],
\t\t"drink": ["Prost~ Im Pandämonium ist's viel stärker!", "Zu schwach... kaum ein Kribbeln~"],
\t\t"use_cigs": ["Eine Zigarette zwischendurch~ Gemütlich."],
\t\t"use_meds": ["Abgelaufen? Genau mein Cocktail~"],
\t\t"use_saw": ["Doppelter Shot, Liebling~"],
\t\t"smug": ["Haha! Ex und hopp, Liebling!", "Was für eine aufregende Runde~"],
\t\t"player_blank_self": ["Oh, mutig, Liebling~ Noch eine Runde?"],
\t\t"player_defeat": ["Gib mir dein Leben, Liebling~ Für immer zusammen!"],
\t\t"hurt": ["Kgh... das hat noch niemand mit mir gemacht~", "Ahh... alles dreht sich! Du bist unglaublich~"],
\t\t"dealer_self_live": ["Ups... ich hab mir den starken eingegossen~"],
\t\t"nervous": ["W-warte, Liebling... mir ist schwindelig...", "Bitte eine Platzpatrone..."],
\t\t"cuffed": ["Handschellen? Ich spiel bei allem mit~", "Wie soll ich jetzt einschenken?!"],
\t\t"cuff_break": ["Frei~ Hast du mich vermisst, Liebling?"],
\t\t"defeat": ["Verlieren... egal, solange ich bei dir bin...", "Lieb mich... bis zum letzten Tropfen..."],
\t},
\t"TR": {
\t\t"greet": ["Uyandın mı tatlım? Bar hâlâ açık~", "Pandemonium'a tekrar hoş geldin~"],
\t\t"aim": ["Tatlım... birazcık ÖLÜME ne dersin?", "Beni sev... son damlasına kadar~"],
\t\t"drink": ["Şerefe~ Pandemonium'dakiler daha sert!", "Çok hafif... hiç tutmadı~"],
\t\t"use_cigs": ["Turlar arası bir sigara~ Keyifli."],
\t\t"use_meds": ["Tarihi geçmiş mi? Tam benlik kokteyl~"],
\t\t"use_saw": ["Duble shot geliyor, tatlım~"],
\t\t"smug": ["Haha! Dibine kadar, tatlım!", "Ne heyecanlı bir turdu~"],
\t\t"player_blank_self": ["Vay, cesursun tatlım~ Bir tur daha?"],
\t\t"player_defeat": ["Hayatını bana ver, tatlım~ Sonsuza dek birlikte!"],
\t\t"hurt": ["Öhö... kimse bana böyle yapmamıştı~", "Ahh... başım dönüyor! İnanılmazsın~"],
\t\t"dealer_self_live": ["Ups... sert olanı kendime doldurdum~"],
\t\t"nervous": ["B-bekle tatlım... her yer dönüyor...", "Ne olur boş çıksın..."],
\t\t"cuffed": ["Kelepçe mi? Her oyuna varım ben~", "Şimdi nasıl içki dolduracağım?!"],
\t\t"cuff_break": ["Özgürüm~ Özledin mi beni, tatlım?"],
\t\t"defeat": ["Kaybetmek... yanındaysam sorun değil...", "Beni sev... son damlasına kadar..."],
\t},
\t"ZHS": {
\t\t"greet": ["醒啦，亲爱的？酒吧还没打烊呢~", "欢迎回到万魔殿~"],
\t\t"aim": ["亲爱的……来点小小的死亡怎么样？", "爱我吧……直到最后一滴~"],
\t\t"drink": ["干杯~ 还是万魔殿的酒更烈呢！", "度数好低……没意思~"],
\t\t"use_cigs": ["中场抽一口~ 真放松。"],
\t\t"use_meds": ["过期药片？正合我口味的特调~"],
\t\t"use_saw": ["给你来杯双倍烈酒，亲爱的~"],
\t\t"smug": ["哈哈！一口闷，亲爱的！", "多刺激的一局呀~"],
\t\t"player_blank_self": ["哦哟，真勇敢呀亲爱的~ 再来一局？"],
\t\t"player_defeat": ["把命交给我吧，亲爱的~ 永远在一起！"],
\t\t"hurt": ["从来没人这样对我过……亲爱的~", "啊啊……天旋地转，你真厉害~"],
\t\t"dealer_self_live": ["哎呀……给自己倒了杯最烈的~"],
\t\t"nervous": ["等、等等亲爱的……头好晕……", "拜托要是空弹呀……"],
\t\t"cuffed": ["手铐？什么玩法我都陪你~", "这样叫我怎么倒酒嘛？！"],
\t\t"cuff_break": ["解开啦~ 想我了吗，亲爱的？"],
\t\t"defeat": ["输了也好……只要能和你在一起……", "爱我吧……直到最后一滴……"],
\t},
\t"ZHT": {
\t\t"greet": ["醒啦，親愛的？酒吧還沒打烊呢~", "歡迎回到萬魔殿~"],
\t\t"aim": ["親愛的……來點小小的死亡怎麼樣？", "愛我吧……直到最後一滴~"],
\t\t"drink": ["乾杯~ 還是萬魔殿的酒更烈呢！", "度數好低……沒意思~"],
\t\t"use_cigs": ["中場抽一口~ 真放鬆。"],
\t\t"use_meds": ["過期藥片？正合我口味的特調~"],
\t\t"use_saw": ["給你來杯雙倍烈酒，親愛的~"],
\t\t"smug": ["哈哈！一口悶，親愛的！", "多刺激的一局呀~"],
\t\t"player_blank_self": ["哦喲，真勇敢呀親愛的~ 再來一局？"],
\t\t"player_defeat": ["把命交給我吧，親愛的~ 永遠在一起！"],
\t\t"hurt": ["從來沒人這樣對我過……親愛的~", "啊啊……天旋地轉，你真厲害~"],
\t\t"dealer_self_live": ["哎呀……給自己倒了杯最烈的~"],
\t\t"nervous": ["等、等等親愛的……頭好暈……", "拜託要是空彈呀……"],
\t\t"cuffed": ["手銬？什麼玩法我都陪你~", "這樣叫我怎麼倒酒嘛？！"],
\t\t"cuff_break": ["解開啦~ 想我了嗎，親愛的？"],
\t\t"defeat": ["輸了也好……只要能和你在一起……", "愛我吧……直到最後一滴……"],
\t},
}

func _ready():
\t_setup_blackout_fam_dealer()
\tif blackout_fam_sprite != null:
\t\tcall_deferred("_replace_dealer_name_everywhere")
\t\tget_tree().create_timer(0.6, false).timeout.connect(_replace_dealer_name_everywhere)

func _mark_blackout_shot(actor : String):
\tblackout_last_shot_actor = actor
\tblackout_last_shot_ms = Time.get_ticks_msec()

func _consume_blackout_shot() -> String:
\tvar actor = blackout_last_shot_actor
\tvar age_ms = Time.get_ticks_msec() - blackout_last_shot_ms
\tblackout_last_shot_actor = ""
\tif actor != "" and age_ms <= 12000:
\t\treturn actor
\treturn ""

func _process(delta):
\tif blackout_fam_sprite == null:
\t\treturn

\t# Track HP changes for automatic hurt / smug / self-shot / meds / defeat reactions
\tif roundManager != null:
\t\tvar hp_opp = int(roundManager.health_opponent)
\t\tvar hp_plr = int(roundManager.health_player)
\t\tif hp_opp > 0:
\t\t\tblackout_seen_positive_hp = true
\t\t\tif blackout_prev_hp_opp <= 0 and blackout_fam_last_line_event == "defeat":
\t\t\t\tblackout_fam_last_line_event = ""
\t\tif blackout_prev_hp_opp >= 0 and hp_opp < blackout_prev_hp_opp:
\t\t\tvar actor_opp = _consume_blackout_shot()
\t\t\tif hp_opp <= 0:
\t\t\t\t_play_fam_reaction("defeat", 4.5, "defeat")
\t\t\telif actor_opp == "dealer_self":
\t\t\t\t_play_fam_reaction("hurt", 3.2, "dealer_self_live")
\t\t\telif actor_opp == "dealer_meds_bad":
\t\t\t\t_play_fam_reaction("hurt", 3.2, "dealer_meds_bad")
\t\t\telse:
\t\t\t\t_play_fam_reaction("hurt", 3.2, "hurt")
\t\telif blackout_prev_hp_opp > 0 and hp_opp > blackout_prev_hp_opp:
\t\t\tif blackout_last_shot_actor == "dealer_meds_good":
\t\t\t\t_consume_blackout_shot()
\t\t\t\t_play_fam_reaction("smug", 2.8, "dealer_meds_good")
\t\telif blackout_prev_hp_plr >= 0 and hp_plr < blackout_prev_hp_plr:
\t\t\tvar actor_plr = _consume_blackout_shot()
\t\t\tif hp_plr <= 0:
\t\t\t\t_play_fam_reaction("smug", 4.5, "player_defeat")
\t\t\telif actor_plr == "player_self":
\t\t\t\t_play_fam_reaction("nervous", 3.0, "player_self_live")
\t\t\telif actor_plr == "player_meds":
\t\t\t\t_play_fam_reaction("smug", 3.0, "player_meds_bad")
\t\t\telse:
\t\t\t\t_play_fam_reaction("smug", 3.0, "player_hit")
\t\tblackout_prev_hp_opp = hp_opp
\t\tblackout_prev_hp_plr = hp_plr

\t# Return from temporary reaction back to base state
\tif blackout_fam_reaction_left > 0.0:
\t\tblackout_fam_reaction_left -= delta
\t\tif blackout_fam_reaction_left <= 0.0:
\t\t\tblackout_fam_reaction_left = 0.0
\t\t\t_set_fam_state(_get_fam_base_state())
\telse:
\t\tvar base_st = _get_fam_base_state()
\t\tif blackout_fam_state != base_st:
\t\t\t_set_fam_state(base_st)

\tif blackout_fam_mat != null and blackout_fam_sprite.is_inside_tree():
\t\tvar cur_pos = blackout_fam_sprite.global_position
\t\tif (not blackout_fam_has_home and cur_pos.x < 24.0) or (roundManager != null and roundManager.dealerAtTable and cur_pos.x < blackout_fam_home_pos.x):
\t\t\tblackout_fam_home_pos = cur_pos
\t\t\tblackout_fam_has_home = true
\t\t\tif blackout_fam_light != null:
\t\t\t\tblackout_fam_light.global_position = blackout_fam_home_pos + Vector3(-2.5, 1.25, 0.0)
\t\tvar ref_x = blackout_fam_home_pos.x if blackout_fam_has_home else 20.25
\t\tvar retreat = max(0.0, cur_pos.x - ref_x)
\t\tvar fade_t = clamp((retreat - 0.6) / 6.5, 0.0, 1.0)
\t\tfade_t = fade_t * fade_t * (3.0 - 2.0 * fade_t)
\t\tvar depth_dim = lerp(1.0, 0.28, fade_t)
\t\tif abs(depth_dim - blackout_fam_last_depth_dim) > 0.004:
\t\t\tblackout_fam_last_depth_dim = depth_dim
\t\t\tblackout_fam_mat.set_shader_parameter("depth_dim", depth_dim)

\tif blackout_fam_sprite.visible:
\t\tblackout_fam_timer += delta
\t\tvar step = 1.0 / max(1.0, blackout_fam_fps)
\t\tif blackout_fam_timer >= step:
\t\t\tblackout_fam_timer -= step
\t\t\tblackout_fam_sprite.frame = (blackout_fam_sprite.frame + 1) % blackout_fam_frames

func _get_fam_base_state() -> String:
\tif roundManager != null:
\t\tif blackout_seen_positive_hp and int(roundManager.health_opponent) <= 0 and blackout_fam_textures.has("defeat"):
\t\t\treturn "defeat"
\t\tif roundManager.dealerCuffed and blackout_fam_textures.has("cuffed"):
\t\t\treturn "cuffed"
\t\tif int(roundManager.health_opponent) == 1 and blackout_fam_textures.has("nervous"):
\t\t\treturn "nervous"
\treturn "idle"

func _set_fam_state(state_name : String):
\tif blackout_fam_sprite == null:
\t\treturn
\tvar target = state_name if blackout_fam_textures.has(state_name) else "idle"
\tif not blackout_fam_textures.has(target):
\t\treturn
\tif blackout_fam_state == target and blackout_fam_sprite.texture == blackout_fam_textures[target]:
\t\treturn
\tblackout_fam_state = target
\tblackout_fam_sprite.texture = blackout_fam_textures[target]
\tblackout_fam_sprite.frame = 0
\tblackout_fam_timer = 0.0
\tif blackout_fam_mat != null:
\t\tblackout_fam_mat.set_shader_parameter("tex_albedo", blackout_fam_textures[target])
\t\tif target == "hurt":
\t\t\tblackout_fam_mat.set_shader_parameter("tint_color", Color(1.0, 0.70, 0.74, 1.0))
\t\t\tif blackout_fam_light != null:
\t\t\t\tblackout_fam_light.light_color = Color(1.0, 0.58, 0.62)
\t\t\t\tblackout_fam_light.light_energy = 7.4
\t\telif target == "defeat":
\t\t\tblackout_fam_mat.set_shader_parameter("tint_color", Color(0.96, 0.78, 0.83, 1.0))
\t\t\tif blackout_fam_light != null:
\t\t\t\tblackout_fam_light.light_color = Color(1.0, 0.72, 0.78)
\t\t\t\tblackout_fam_light.light_energy = 6.2
\t\telif target == "nervous" or target == "cuffed":
\t\t\tblackout_fam_mat.set_shader_parameter("tint_color", Color(1.0, 0.80, 0.87, 1.0))
\t\t\tif blackout_fam_light != null:
\t\t\t\tblackout_fam_light.light_color = Color(1.0, 0.76, 0.82)
\t\t\t\tblackout_fam_light.light_energy = 6.6
\t\telif target == "smug" or target == "aim":
\t\t\tblackout_fam_mat.set_shader_parameter("tint_color", Color(1.0, 0.82, 0.86, 1.0))
\t\t\tif blackout_fam_light != null:
\t\t\t\tblackout_fam_light.light_color = Color(1.0, 0.76, 0.80)
\t\t\t\tblackout_fam_light.light_energy = 6.8
\t\telse:
\t\t\tblackout_fam_mat.set_shader_parameter("tint_color", Color(1.0, 0.82, 0.86, 1.0))
\t\t\tif blackout_fam_light != null:
\t\t\t\tblackout_fam_light.light_color = Color(1.0, 0.76, 0.80)
\t\t\t\tblackout_fam_light.light_energy = 6.6
\telse:
\t\tif target == "hurt" or target == "defeat":
\t\t\tblackout_fam_sprite.modulate = Color(1.0, 0.78, 0.80, 1.0)
\t\telse:
\t\t\tblackout_fam_sprite.modulate = Color(0.90, 0.86, 0.92, 1.0)

func _normalize_fam_locale() -> String:
\tvar raw = TranslationServer.get_locale()
\tif raw == "":
\t\treturn "EN"
\tif blackout_fam_lines.has(raw):
\t\treturn raw
\tvar up = raw.to_upper().replace("-", "_")
\tif blackout_fam_lines.has(up):
\t\treturn up
\tvar norm_space = up.replace("_", " ")
\tif blackout_fam_lines.has(norm_space):
\t\treturn norm_space
\tif up.begins_with("PT_BR") or up == "BR":
\t\treturn "BR"
\tif up.begins_with("ES_419") or up.begins_with("ES_MX") or up.begins_with("ES_AR") or up.begins_with("ES_LA") or up.contains("LATAM"):
\t\treturn "ES LATAM"
\tif up.begins_with("ZH_TW") or up.begins_with("ZH_HK") or up.begins_with("ZH_HANT") or up == "ZHT":
\t\treturn "ZHT"
\tif up.begins_with("ZH") or up == "ZHS":
\t\treturn "ZHS"
\tif up.begins_with("UK") or up.begins_with("UA"):
\t\treturn "UA"
\tif up.begins_with("ET") or up.begins_with("EE"):
\t\treturn "EE"
\tif up.begins_with("RU"):
\t\treturn "RU"
\tif up.begins_with("JA") or up.begins_with("JP"):
\t\treturn "JA"
\tif up.begins_with("KO"):
\t\treturn "KO"
\tif up.begins_with("FR"):
\t\treturn "FR"
\tif up.begins_with("IT"):
\t\treturn "IT"
\tif up.begins_with("DE"):
\t\treturn "DE"
\tif up.begins_with("PL"):
\t\treturn "PL"
\tif up.begins_with("PT"):
\t\treturn "PT"
\tif up.begins_with("TR"):
\t\treturn "TR"
\tif up.begins_with("ES"):
\t\treturn "ES"
\treturn "EN"

func _resolve_fam_line_key(pool : Dictionary, event_key : String) -> String:
\tif pool.has(event_key):
\t\treturn event_key
\tvar fallback_map : Dictionary = {
\t\t"grab_gun": "aim",
\t\t"shoot_player": "aim",
\t\t"shoot_player_sawed": "use_saw",
\t\t"shoot_self": "aim",
\t\t"player_hit": "smug",
\t\t"player_self_live": "nervous",
\t\t"player_defeat": "smug",
\t\t"player_low_hp": "smug",
\t\t"dealer_dodge": "smug",
\t\t"player_blank_dealer": "smug",
\t\t"player_blank_self": "smug",
\t\t"dealer_miss": "nervous",
\t\t"dealer_self_live": "hurt",
\t\t"dealer_meds_bad": "hurt",
\t\t"dealer_meds_good": "smug",
\t\t"player_meds_bad": "smug",
\t\t"player_grab": "nervous",
\t\t"cuff_player": "smug",
\t\t"cuff_break": "smug",
\t\t"steal_item": "smug",
\t\t"use_cigs": "",
\t\t"use_meds": "nervous",
\t\t"use_glass": "aim",
\t\t"use_saw": "aim",
\t\t"use_phone": "",
\t\t"use_inverter": "smug",
\t\t"wire_cut": "aim",
\t\t"final_show_repeat": "greet",
\t\t"no_space": "smug",
\t}
\tvar mapped = str(fallback_map.get(event_key, event_key))
\tif mapped == "":
\t\treturn ""
\tif pool.has(mapped):
\t\treturn mapped
\treturn ""

func _pick_fam_line(event_key : String) -> String:
\tvar loc = _normalize_fam_locale()
\tvar pool : Dictionary = blackout_fam_lines.get(loc, blackout_fam_lines["EN"])
\tvar resolved_key = _resolve_fam_line_key(pool, event_key)
\tif resolved_key == "":
\t\treturn ""
\tvar lines : Array = pool.get(resolved_key, [])
\tif lines.is_empty():
\t\tvar en_pool : Dictionary = blackout_fam_lines["EN"]
\t\tresolved_key = _resolve_fam_line_key(en_pool, event_key)
\t\tif resolved_key == "":
\t\t\treturn ""
\t\tlines = en_pool.get(resolved_key, [])
\tif lines.is_empty():
\t\treturn ""
\tvar bag_key = loc + ":" + resolved_key
\tif not blackout_fam_bags.has(bag_key) or blackout_fam_bags[bag_key].is_empty():
\t\tvar fresh : Array = lines.duplicate()
\t\tfresh.shuffle()
\t\tvar prev_line = str(blackout_fam_last_picked_line.get(bag_key, ""))
\t\tif fresh.size() > 1 and str(fresh[-1]) == prev_line:
\t\t\tvar swap_idx = randi() % (fresh.size() - 1)
\t\t\tvar tmp = fresh[-1]
\t\t\tfresh[-1] = fresh[swap_idx]
\t\t\tfresh[swap_idx] = tmp
\t\tblackout_fam_bags[bag_key] = fresh
\tvar chosen = str(blackout_fam_bags[bag_key].pop_back())
\tblackout_fam_last_picked_line[bag_key] = chosen
\treturn chosen

func _say_fam_line(event_key : String, duration_s : float = 3.8, chance : float = 0.85):
\tif OS.get_environment("BLACKOUT_FAM_LINES") == "0":
\t\treturn
\tif blackout_fam_sprite == null or shellLoader == null or shellLoader.dialogue == null:
\t\treturn
\tshellLoader.dialogue.set_meta("blackout_dealer_ai", self)
\tvar now_ms = Time.get_ticks_msec()
\tvar is_priority = (event_key in ["defeat", "player_defeat", "hurt", "dealer_self_live", "dealer_meds_bad", "dealer_meds_good", "player_hit", "player_self_live", "player_meds_bad", "dealer_dodge", "dealer_miss", "player_blank_dealer", "player_blank_self", "cuff_break", "shoot_player", "shoot_player_sawed", "shoot_self"])
\tif blackout_fam_last_line_event == "defeat" and event_key != "defeat" and (roundManager == null or int(roundManager.health_opponent) <= 0):
\t\treturn
\tif (now_ms - blackout_fam_last_line_ms) < 2200 and not is_priority:
\t\treturn
\tif randf() > chance:
\t\treturn
\tvar line = _pick_fam_line(event_key)
\tif line == "":
\t\treturn
\tblackout_fam_last_line_ms = now_ms
\tblackout_fam_last_line_event = event_key
\tshellLoader.dialogue.dealerLowPitched = (event_key in ["defeat", "player_defeat", "wire_cut", "final_show_repeat"])
\tvar show_s = clamp(max(duration_s, 2.3 + float(line.length()) * 0.06), 3.8, 5.8)
\tshellLoader.dialogue.ShowText_ForDuration(line, show_s)

func _get_fam_display_name() -> String:
\tvar loc = _normalize_fam_locale()
\tif loc == "RU" or loc == "UA":
\t\treturn BLACKOUT_FAM_NAME_RU
\treturn BLACKOUT_FAM_NAME_EN

func _apply_blackout_language():
\tvar forced_lang = OS.get_environment("BLACKOUT_LANGUAGE").strip_edges().to_upper()
\tif forced_lang == "RU" or forced_lang == "EN":
\t\tif TranslationServer.get_locale().to_upper() != forced_lang:
\t\t\tTranslationServer.set_locale(forced_lang)

func _replace_dealer_name_everywhere():
\t_apply_blackout_language()
\tvar fam_name = _get_fam_display_name()
\tvar old_tr = tr("DEALER").strip_edges().to_upper()

\t# 1. Override translation key "DEALER" on the fly for dynamic tr() calls
\tvar custom_tr = Translation.new()
\tcustom_tr.locale = TranslationServer.get_locale()
\tcustom_tr.add_message("DEALER", fam_name)
\tcustom_tr.add_message("dealer", fam_name)
\tTranslationServer.add_translation(custom_tr)

\t# 2. Recursively patch existing Label3D / Label / RichTextLabel nodes
\tvar trace_labels = OS.get_environment("BLACKOUT_TRACE") == "1"
\t_patch_dealer_labels_recursive(get_tree().root, old_tr, fam_name, trace_labels)

func _patch_dealer_labels_recursive(node : Node, old_tr : String, fam_name : String, trace_labels : bool):
\tif node is Label3D or node is Label or node is RichTextLabel:
\t\tvar t : String = str(node.text).strip_edges()
\t\tvar up : String = t.to_upper()
\t\tif up == "DEALER" or up == "ДИЛЕР" or (old_tr != "" and up == old_tr):
\t\t\tnode.text = fam_name
\t\t\tif node is Label:
\t\t\t\tnode.auto_translate = false
\t\t\tif trace_labels:
\t\t\t\tprint("[BLACKOUT] LABEL_REPLACED node=%s cls=%s old='%s' -> '%s'" % [node.name, node.get_class(), t, fam_name])
\tfor child in node.get_children():
\t\t_patch_dealer_labels_recursive(child, old_tr, fam_name, trace_labels)

func _load_wav_stream(file_path : String) -> AudioStreamWAV:
\tvar buf = FileAccess.get_file_as_bytes(file_path)
\tif buf.size() < 44:
\t\treturn null
\tif buf.slice(0, 4).get_string_from_ascii() != "RIFF" or buf.slice(8, 12).get_string_from_ascii() != "WAVE":
\t\treturn null
\tvar pos = 12
\tvar audio_fmt = 1
\tvar channels = 1
\tvar sample_rate = 44100
\tvar bits_per_sample = 16
\tvar pcm_data := PackedByteArray()
\twhile pos + 8 <= buf.size():
\t\tvar chunk_id = buf.slice(pos, pos + 4).get_string_from_ascii()
\t\tvar chunk_size = buf.decode_u32(pos + 4)
\t\tvar data_start = pos + 8
\t\tif data_start + chunk_size > buf.size():
\t\t\tbreak
\t\tif chunk_id == "fmt " and chunk_size >= 16:
\t\t\taudio_fmt = buf.decode_u16(data_start)
\t\t\tchannels = buf.decode_u16(data_start + 2)
\t\t\tsample_rate = buf.decode_u32(data_start + 4)
\t\t\tbits_per_sample = buf.decode_u16(data_start + 14)
\t\telif chunk_id == "data":
\t\t\tpcm_data = buf.slice(data_start, data_start + chunk_size)
\t\t\tbreak
\t\tpos = data_start + chunk_size + (chunk_size % 2)
\tif pcm_data.is_empty() or audio_fmt != 1 or (bits_per_sample != 8 and bits_per_sample != 16):
\t\treturn null
\tvar wav = AudioStreamWAV.new()
\twav.data = pcm_data
\twav.mix_rate = sample_rate
\twav.stereo = (channels >= 2)
\twav.format = AudioStreamWAV.FORMAT_8_BITS if bits_per_sample == 8 else AudioStreamWAV.FORMAT_16_BITS
\treturn wav

func _load_fam_audio_stream(file_path : String) -> AudioStream:
\tvar lc = file_path.to_lower()
\tif lc.ends_with(".wav"):
\t\treturn _load_wav_stream(file_path)
\tif lc.ends_with(".mp3"):
\t\tvar mp3_bytes = FileAccess.get_file_as_bytes(file_path)
\t\tif mp3_bytes.is_empty():
\t\t\treturn null
\t\tvar mp3 = AudioStreamMP3.new()
\t\tmp3.data = mp3_bytes
\t\treturn mp3
\tif lc.ends_with(".ogg") and ClassDB.class_has_method(&"AudioStreamOggVorbis", &"load_from_file"):
\t\tvar ogg_inst = AudioStreamOggVorbis.new()
\t\treturn ogg_inst.call(&"load_from_file", file_path)
\treturn null

func _play_fam_voice(event_key : String, fallback_state : String = ""):
\tvar voice_dir = OS.get_environment("BLACKOUT_FAM_VOICE_DIR")
\tif voice_dir == "" or blackout_fam_voice_player == null:
\t\treturn
\tvar candidates : Array[String] = []
\tvar _voice_keys : Array[String] = []
\tif event_key != "":
\t\t_voice_keys.append(event_key)
\tif fallback_state != "" and fallback_state != event_key:
\t\t_voice_keys.append(fallback_state)
\tfor key in _voice_keys:
\t\tfor ext in [".wav", ".mp3", ".ogg"]:
\t\t\tvar direct = voice_dir.path_join(key + ext)
\t\t\tif FileAccess.file_exists(direct):
\t\t\t\tcandidates.append(direct)
\t\t\tfor i in range(1, 5):
\t\t\t\tvar numbered = voice_dir.path_join("%s_%d%s" % [key, i, ext])
\t\t\t\tif FileAccess.file_exists(numbered):
\t\t\t\t\tcandidates.append(numbered)
\t\tif not candidates.is_empty():
\t\t\tbreak
\tif candidates.is_empty():
\t\treturn
\tvar pick = candidates[randi() % candidates.size()]
\tvar stream = _load_fam_audio_stream(pick)
\tif stream != null:
\t\tblackout_fam_voice_player.stream = stream
\t\tblackout_fam_voice_player.play()

func _play_fam_reaction(state_name : String, duration_s : float, line_event : String = ""):
\tif blackout_fam_sprite == null:
\t\treturn
\t_set_fam_state(state_name)
\tblackout_fam_reaction_left = max(0.2, duration_s)
\tvar ev = line_event if line_event != "" else state_name
\tvar chance = 0.88
\tif ev == "player_grab":
\t\tchance = 0.55
\telif ev in ["greet", "defeat", "player_defeat", "hurt", "dealer_self_live", "dealer_meds_bad", "dealer_meds_good", "player_hit", "player_self_live", "player_meds_bad", "dealer_dodge", "dealer_miss", "player_blank_dealer", "player_blank_self", "cuffed", "cuff_break", "cuff_player", "steal_item", "shoot_player", "shoot_player_sawed", "shoot_self", "use_saw", "use_inverter"]:
\t\tchance = 1.0
\t_say_fam_line(ev, max(duration_s, 3.8), chance)
\t_play_fam_voice(ev, state_name)

func _create_white_glove_material() -> StandardMaterial3D:
\tvar m = StandardMaterial3D.new()
\tm.albedo_color = Color(0.90, 0.89, 0.92, 1.0)
\tm.roughness = 0.68
\tm.metallic = 0.0
\treturn m

func _desc_has_prop_keyword(text_lc : String) -> bool:
\tfor kw in ["shotgun", "shell", "beer", "can", "cig", "smoke", "saw", "blade", "cuff", "phone", "pill", "bottle", "med", "mag", "glass", "inv", "syringe", "needle", "adrenaline", "zippo", "lighter"]:
\t\tif text_lc.contains(kw):
\t\t\treturn true
\treturn false

func _desc_has_hand_keyword(sname : String, mname : String, tfile : String) -> bool:
\tfor field in [sname, mname, tfile]:
\t\tif field.contains("skin"):
\t\t\treturn true
\tfor field in [sname, mname]:
\t\tif field.contains("dealer hand") or field.contains("glove"):
\t\t\treturn true
\treturn false

func _tint_node_meshes_recursive(node : Node, mat : Material, root_tag : String, trace_gloves : bool):
\tif node == null:
\t\treturn
\tif node is MeshInstance3D:
\t\tvar mi := node as MeshInstance3D
\t\tif mi.mesh != null:
\t\t\tvar sc = mi.mesh.get_surface_count()
\t\t\tvar node_lc = mi.name.to_lower()
\t\t\tfor s in range(sc):
\t\t\t\tvar orig = mi.get_active_material(s)
\t\t\t\tvar sname = mi.mesh.surface_get_name(s).to_lower()
\t\t\t\tvar mname = orig.resource_name.to_lower() if orig != null else ""
\t\t\t\tvar tpath = ""
\t\t\t\tif orig is BaseMaterial3D and orig.albedo_texture != null:
\t\t\t\t\ttpath = orig.albedo_texture.resource_path.to_lower()
\t\t\t\tvar tfile = tpath.get_file()
\t\t\t\tvar should_tint = _desc_has_hand_keyword(sname, mname, tfile)
\t\t\t\tif not should_tint and root_tag.begins_with("ShellLoader:") and not _desc_has_prop_keyword(node_lc + " " + sname + " " + mname + " " + tfile):
\t\t\t\t\tshould_tint = true
\t\t\t\tif should_tint:
\t\t\t\t\tmi.set_surface_override_material(s, mat)
\t\t\t\tif trace_gloves:
\t\t\t\t\tprint("[BLACKOUT] GLOVE_SURF root=%s node=%s s=%d/%d sname='%s' mat='%s' file='%s' -> %s" % [root_tag, mi.name, s, sc, sname, mname, tfile, "WHITE" if should_tint else "SKIP"])
\tfor ch in node.get_children():
\t\t_tint_node_meshes_recursive(ch, mat, root_tag, trace_gloves)

func _apply_fam_white_gloves():
\tif OS.get_environment("BLACKOUT_FAM_WHITE_GLOVES") == "0":
\t\treturn
\tvar trace_gloves = OS.get_environment("BLACKOUT_TRACE") == "1"
\tvar glove_mat = _create_white_glove_material()
\tif hands != null:
\t\tvar hand_roots : Array[Node] = []
\t\tif hands.hand_defaultL != null: hand_roots.append(hands.hand_defaultL)
\t\tif hands.hand_defaultR != null: hand_roots.append(hands.hand_defaultR)
\t\tif hands.handParent_L != null: hand_roots.append(hands.handParent_L)
\t\tif hands.handParent_R != null: hand_roots.append(hands.handParent_R)
\t\tfor h in hands.handArray_L:
\t\t\tif h != null and not hand_roots.has(h): hand_roots.append(h)
\t\tfor h in hands.handArray_R:
\t\t\tif h != null and not hand_roots.has(h): hand_roots.append(h)
\t\tfor h in hand_roots:
\t\t\t_tint_node_meshes_recursive(h, glove_mat, "HandManager:" + h.name, trace_gloves)
\tif shellLoader != null:
\t\tif shellLoader.shotgunHand_L != null:
\t\t\t_tint_node_meshes_recursive(shellLoader.shotgunHand_L, glove_mat, "ShellLoader:shotgunHand_L", trace_gloves)
\t\tif shellLoader.shotgunHand_R != null:
\t\t\t_tint_node_meshes_recursive(shellLoader.shotgunHand_R, glove_mat, "ShellLoader:shotgunHand_R", trace_gloves)
\tif trace_gloves:
\t\tprint("[BLACKOUT] GLOVES_DONE white_gloves_applied=true")

func _load_external_png_texture(file_path : String) -> ImageTexture:
\tif file_path == "" or not FileAccess.file_exists(file_path):
\t\treturn null
\tvar img = Image.new()
\tvar err = img.load(file_path)
\tif err != OK:
\t\treturn null
\treturn ImageTexture.create_from_image(img)

func _hide_original_dealer_meshes():
\tif dealermesh_normal != null:
\t\tdealermesh_normal.set_layer_mask_value(1, false)
\t\tdealermesh_normal.visible = false
\tif dealermesh_crushed != null:
\t\tdealermesh_crushed.set_layer_mask_value(1, false)
\t\tdealermesh_crushed.visible = false

func _create_fam_atmosphere_material() -> ShaderMaterial:
\tvar sh = Shader.new()
\tsh.code = """
shader_type spatial;
render_mode blend_mix, depth_draw_opaque, cull_disabled, diffuse_lambert_wrap;

uniform sampler2D tex_albedo : source_color, filter_linear_mipmap;
uniform vec4 tint_color : source_color = vec4(1.0, 0.82, 0.86, 1.0);
uniform float brightness = 0.98;
uniform float contrast = 1.15;
uniform float sat_boost = 1.85;
uniform float dark_floor = 0.24;
uniform float bottom_shadow = 0.72;
uniform float edge_vignette = 0.28;
uniform float rim_boost = 0.22;
uniform float depth_dim = 1.0;

void vertex() {
\tMODELVIEW_MATRIX = VIEW_MATRIX * mat4(
\t\tvec4(normalize(cross(vec3(0.0, 1.0, 0.0), INV_VIEW_MATRIX[2].xyz)), 0.0),
\t\tvec4(0.0, 1.0, 0.0, 0.0),
\t\tvec4(normalize(cross(INV_VIEW_MATRIX[0].xyz, vec3(0.0, 1.0, 0.0))), 0.0),
\t\tMODEL_MATRIX[3]
\t);
\tMODELVIEW_MATRIX = MODELVIEW_MATRIX * mat4(
\t\tvec4(length(MODEL_MATRIX[0].xyz), 0.0, 0.0, 0.0),
\t\tvec4(0.0, length(MODEL_MATRIX[1].xyz), 0.0, 0.0),
\t\tvec4(0.0, 0.0, length(MODEL_MATRIX[2].xyz), 0.0),
\t\tvec4(0.0, 0.0, 0.0, 1.0)
\t);
\tMODELVIEW_NORMAL_MATRIX = mat3(MODELVIEW_MATRIX);
\tNORMAL = normalize(vec3(0.0, 0.18, 1.0));
}

void fragment() {
\tvec4 tex = texture(tex_albedo, UV);

\tfloat alpha = smoothstep(0.18, 0.85, tex.a);
\tif (alpha < 0.02) {
\t\tdiscard;
\t}

\tvec2 cell = fract(UV * vec2(4.0, 4.0));

\tfloat bot_mask = 1.0 - smoothstep(0.64, 0.98, cell.y) * bottom_shadow;
\tfloat top_light = mix(1.06, 0.84, smoothstep(0.18, 0.88, cell.y));

\tfloat rad = length((cell - vec2(0.5, 0.44)) * vec2(1.05, 0.90));
\tfloat vig = 1.0 - smoothstep(0.38, 0.85, rad) * edge_vignette;

\tfloat lum = dot(tex.rgb, vec3(0.2126, 0.7152, 0.0722));
\tvec3 sat_rgb = clamp(mix(vec3(lum), tex.rgb, sat_boost), vec3(0.0), vec3(1.0));
\tvec3 col = pow(max(sat_rgb, vec3(0.0)), vec3(contrast)) * brightness;
\tcol *= tint_color.rgb * bot_mask * top_light * vig;

\tALBEDO = col * depth_dim;
\tROUGHNESS = 0.92;
\tSPECULAR = 0.05;
\tEMISSION = col * (dark_floor + (1.0 - smoothstep(0.0, 0.45, rad)) * rim_boost) * (depth_dim * depth_dim);
\tALPHA = alpha;
}
"""
\tvar mat = ShaderMaterial.new()
\tmat.shader = sh
\treturn mat

func _setup_blackout_fam_dealer():
\tvar fam_dir = OS.get_environment("BLACKOUT_FAM_DIR")
\tif fam_dir == "":
\t\treturn
\tfor st in ["idle", "greet", "aim", "drink", "smug", "hurt", "nervous", "cuffed", "defeat"]:
\t\tvar tex = _load_external_png_texture(fam_dir.path_join("fam_" + st + ".png"))
\t\tif tex != null:
\t\t\tblackout_fam_textures[st] = tex
\tif not blackout_fam_textures.has("idle"):
\t\treturn

\t_hide_original_dealer_meshes()
\tcall_deferred("_apply_fam_white_gloves")
\tif shellLoader != null and shellLoader.dialogue != null:
\t\tshellLoader.dialogue.set_meta("blackout_dealer_ai", self)

\tif blackout_fam_voice_player == null:
\t\tblackout_fam_voice_player = AudioStreamPlayer.new()
\t\tblackout_fam_voice_player.name = "BlackoutFamVoicePlayer"
\t\tadd_child(blackout_fam_voice_player)

\tvar parent_node = dealermesh_normal.get_parent() if dealermesh_normal != null else self
\tvar sp = Sprite3D.new()
\tsp.name = "BlackoutFamSprite"
\tsp.texture = blackout_fam_textures["idle"]
\tsp.hframes = 4
\tsp.vframes = 4
\tsp.frame = 0
\tsp.centered = true
\tsp.billboard = BaseMaterial3D.BILLBOARD_FIXED_Y
\tsp.alpha_cut = SpriteBase3D.ALPHA_CUT_DISABLED
\tsp.transparent = true
\tsp.double_sided = true

\tvar scale_str = OS.get_environment("BLACKOUT_FAM_PIXEL_SIZE")
\tsp.pixel_size = float(scale_str) if scale_str != "" else 0.0102
\tvar y_off_str = OS.get_environment("BLACKOUT_FAM_Y_OFFSET")
\tvar y_off = float(y_off_str) if y_off_str != "" else 0.52
\tvar z_off_str = OS.get_environment("BLACKOUT_FAM_Z_OFFSET")
\tvar z_off = float(z_off_str) if z_off_str != "" else 0.0

\tif dealermesh_normal != null:
\t\tsp.position = dealermesh_normal.position + Vector3(0.0, y_off, z_off)
\tparent_node.add_child(sp)
\tblackout_fam_sprite = sp

\tif OS.get_environment("BLACKOUT_FAM_ATMOSPHERE") != "0":
\t\tsp.shaded = true
\t\tblackout_fam_mat = _create_fam_atmosphere_material()
\t\tblackout_fam_mat.set_shader_parameter("tex_albedo", blackout_fam_textures["idle"])
\t\tvar bright_str = OS.get_environment("BLACKOUT_FAM_BRIGHTNESS")
\t\tif bright_str != "":
\t\t\tblackout_fam_mat.set_shader_parameter("brightness", clamp(float(bright_str), 0.25, 2.0))
\t\tvar sat_str = OS.get_environment("BLACKOUT_FAM_SATURATION")
\t\tif sat_str != "":
\t\t\tblackout_fam_mat.set_shader_parameter("sat_boost", clamp(float(sat_str), 0.5, 3.0))
\t\tsp.material_override = blackout_fam_mat

\t\tvar fam_light = OmniLight3D.new()
\t\tfam_light.name = "BlackoutFamLight"
\t\tfam_light.light_color = Color(1.0, 0.76, 0.80)
\t\tfam_light.light_energy = 6.6
\t\tfam_light.omni_range = 8.5
\t\tfam_light.omni_attenuation = 1.2
\t\tfam_light.shadow_enabled = false
\t\tadd_child(fam_light)
\t\tif sp.is_inside_tree():
\t\t\tvar p0 = sp.global_position
\t\t\tif p0.x < 24.0:
\t\t\t\tblackout_fam_home_pos = p0
\t\t\t\tblackout_fam_has_home = true
\t\t\tfam_light.global_position = blackout_fam_home_pos + Vector3(-2.5, 1.25, 0.0)
\t\t\tvar init_retreat = max(0.0, p0.x - blackout_fam_home_pos.x)
\t\t\tvar init_t = clamp((init_retreat - 0.6) / 6.5, 0.0, 1.0)
\t\t\tinit_t = init_t * init_t * (3.0 - 2.0 * init_t)
\t\t\tblackout_fam_last_depth_dim = lerp(1.0, 0.28, init_t)
\t\t\tblackout_fam_mat.set_shader_parameter("depth_dim", blackout_fam_last_depth_dim)
\t\telse:
\t\t\tfam_light.position = Vector3(17.75, 4.67, -0.48)
\t\tblackout_fam_light = fam_light
\telse:
\t\tsp.shaded = false
\t\tsp.modulate = Color(0.90, 0.86, 0.92, 1.0)

\tblackout_fam_state = "idle"'''

DIALOGUE_WRAP_BLOCK = (
    'func _blackout_wrap_and_fit(activeText : String) -> String:\n'
    '\tvar txt = activeText.strip_edges()\n'
    '\tif txt == "":\n'
    '\t\tdialogueUI_backdrop.pivot_offset = Vector2.ZERO\n'
    '\t\tdialogueUI_backdrop.scale = Vector2.ONE\n'
    '\t\tdialogueUI_backdrop.size = Vector2.ZERO\n'
    '\t\treturn txt\n'
    '\tif not txt.contains("\\n") and txt.length() > 30:\n'
    '\t\tvar mid = int(txt.length() / 2)\n'
    '\t\tvar split_idx = -1\n'
    '\t\tfor d in range(0, 14):\n'
    '\t\t\tif mid + d < txt.length() and txt[mid + d] == " ":\n'
    '\t\t\t\tsplit_idx = mid + d\n'
    '\t\t\t\tbreak\n'
    '\t\t\tif mid - d > 4 and txt[mid - d] == " ":\n'
    '\t\t\t\tsplit_idx = mid - d\n'
    '\t\t\t\tbreak\n'
    '\t\tif split_idx > 0:\n'
    '\t\t\ttxt = txt.substr(0, split_idx) + "\\n" + txt.substr(split_idx + 1).strip_edges()\n'
    '\tvar lines = txt.split("\\n")\n'
    '\tvar font : Font = dialogueUI.get_theme_font("font")\n'
    '\tvar font_size : int = dialogueUI.get_theme_font_size("font_size")\n'
    '\tif font_size <= 0:\n'
    '\t\tfont_size = 23\n'
    '\tvar line_spacing : float = float(dialogueUI.get_theme_constant("line_spacing"))\n'
    '\tvar max_w : float = 0.0\n'
    '\tvar line_h : float = float(font_size)\n'
    '\tif font != null:\n'
    '\t\tline_h = font.get_height(font_size)\n'
    '\t\tfor l in lines:\n'
    '\t\t\tvar l_sz : Vector2 = font.get_string_size(l, HORIZONTAL_ALIGNMENT_LEFT, -1, font_size)\n'
    '\t\t\tif l_sz.x > max_w:\n'
    '\t\t\t\tmax_w = l_sz.x\n'
    '\telse:\n'
    '\t\tfor l in lines:\n'
    '\t\t\tmax_w = max(max_w, float(l.length()) * float(font_size) * 0.6)\n'
    '\tvar total_h : float = line_h * float(lines.size()) + line_spacing * float(max(0, lines.size() - 1))\n'
    '\tvar pad_x : float = max(12.0, float(font_size) * 0.55)\n'
    '\tvar pad_y : float = max(4.0, float(font_size) * 0.22)\n'
    '\tvar max_box_w : float = dialogueUI.size.x - 16.0 if dialogueUI.size.x > 32.0 else 944.0\n'
    '\tvar box_w : float = clamp(ceil(max_w + pad_x * 2.0), 32.0, max_box_w)\n'
    '\tvar box_h : float = max(line_h + pad_y * 2.0, ceil(total_h + pad_y * 2.0))\n'
    '\tvar center : Vector2 = dialogueUI.position + dialogueUI.size * 0.5\n'
    '\tdialogueUI_backdrop.pivot_offset = Vector2.ZERO\n'
    '\tdialogueUI_backdrop.scale = Vector2.ONE\n'
    '\tdialogueUI_backdrop.size = Vector2(box_w, box_h)\n'
    '\tdialogueUI_backdrop.position = Vector2(round(center.x - box_w * 0.5), round(center.y - box_h * 0.5))\n'
    '\treturn txt'
)

GLOBAL_HELPERS_BLOCK = 'var blackout_crossover_used : bool = false\nvar blackout_crossover_active : bool = false\n\nfunc is_blackout_crossover_requested() -> bool:\n\tif blackout_crossover_used:\n\t\treturn false\n\tif OS.get_environment("BLACKOUT_ROULETTE") == "1":\n\t\treturn true\n\tfor arg in OS.get_cmdline_args():\n\t\tif arg == "--blackout-crossover":\n\t\t\treturn true\n\tfor arg in OS.get_cmdline_user_args():\n\t\tif arg == "--blackout-crossover":\n\t\t\treturn true\n\treturn false\n\nfunc blackout_trace(msg : String) -> void:\n\tif OS.get_environment("BLACKOUT_TRACE") != "1":\n\t\treturn\n\tvar f = FileAccess.open("user://blackout_trace.log", FileAccess.READ_WRITE)\n\tif f == null:\n\t\tf = FileAccess.open("user://blackout_trace.log", FileAccess.WRITE)\n\tif f != null:\n\t\tf.seek_end()\n\t\tf.store_line(str(Time.get_ticks_msec()) + "ms: " + msg)\n\t\tf.close()'

GLOBAL_LANG_BLOCK = '\tvar forced_lang = OS.get_environment("BLACKOUT_LANGUAGE").strip_edges().to_upper()\n\tif forced_lang == "RU" or forced_lang == "EN":\n\t\tTranslationServer.set_locale(forced_lang)'

INTRO_READY_BLOCK = '\tif GlobalVariables.blackout_crossover_active:\n\t\tGlobalVariables.blackout_crossover_active = false\n\t\tviewblocker.visible = true\n\t\troundManager.playerData.hasSignedWaiver = true\n\t\tawait get_tree().process_frame\n\t\tBlackoutTableRevivalStart()\n\t\treturn'

INTRO_REVIVAL_BLOCK = 'func BlackoutTableRevivalStart():\n\tGlobalVariables.blackout_trace("IntroManager.BlackoutTableRevivalStart entered")\n\tsmokerdude_revival.visible = false\n\troundManager.playerData.hasSignedWaiver = true\n\troundManager.playerData.hasReadIntroduction = true\n\troundManager.playerData.hasReadItemSwapIntroduction = true\n\troundManager.playerData.hasReadItemDistributionIntro = true\n\troundManager.playerData.hasReadItemDistributionIntro2 = true\n\troundManager.playerData.numberOfDialogueRead = 3\n\troundManager.playerData.skippingShellDescription = false\n\troundManager.playerData.indicatorShown = true\n\troundManager.playerData.cutterDialogueRead = true\n\troundManager.playerData.seenHint = true\n\troundManager.playerData.seenGod = true\n\troundManager.playerData.playerEnteringFromDeath = false\n\troundManager.playerData.enteringFromTrueDeath = false\n\tvar batch_env = OS.get_environment("BLACKOUT_START_BATCH")\n\tif batch_env.is_valid_int():\n\t\troundManager.playerData.currentBatchIndex = clampi(int(batch_env), 0, 2)\n\telse:\n\t\troundManager.playerData.currentBatchIndex = 0\n\tvar pname = OS.get_environment("BLACKOUT_PLAYER_NAME").strip_edges()\n\tif pname == "":\n\t\tpname = "PLAYER"\n\troundManager.playerData.playername = " " + pname.left(6).to_upper()\n\troundManager.dealerHasGreeted = true\n\troundManager.shellSpawner.skipDialoguePresented = true\n\troundManager.counting = true\n\n\tpipeline.AdjustSettings(pipeline.scene)\n\tblockout.HideClub()\n\tif roundManager.camera != null:\n\t\tfor s in roundManager.camera.socketArray:\n\t\t\tif s.socketName == "home":\n\t\t\t\troundManager.camera.moving = false\n\t\t\t\troundManager.camera.activeSocket = "home"\n\t\t\t\troundManager.camera.cam.transform.origin = s.pos\n\t\t\t\troundManager.camera.cam.rotation_degrees = s.rot\n\t\t\t\troundManager.camera.cam.fov = s.fov\n\t\t\t\tbreak\n\n\tvar increment = musicmanager.trackArray[roundManager.playerData.currentBatchIndex].bpmIncrement\n\tbpmlight.delay = increment\n\tmusicmanager.LoadTrack()\n\tbpmlight.BeginMainLoop()\n\n\tif roundManager.death != null:\n\t\troundManager.death.speaker_playerDefib.play()\n\t\tawait get_tree().create_timer(.25, false).timeout\n\t\troundManager.death.speaker_heartbeat.play()\n\t\tanimator_pp.play("revival brightness")\n\t\troundManager.death.defibParent.visible = true\n\t\troundManager.death.animator_playerDefib.play("RESET")\n\t\tviewblocker.visible = false\n\t\tfilter.BeginPan(filter.lowPassMaxValue, filter.lowPassDefaultValue)\n\t\tcameraShaker.Shake()\n\t\tGlobalVariables.blackout_trace("Calling roundManager.BeginMainGame() batch=" + str(roundManager.playerData.currentBatchIndex))\n\t\troundManager.BeginMainGame()\n\t\tawait get_tree().create_timer(.6, false).timeout\n\t\troundManager.death.animator_playerDefib.play("remove defib device")\n\t\tawait get_tree().create_timer(.4, false).timeout\n\t\troundManager.death.defibParent.visible = false\n\telse:\n\t\tviewblocker.visible = false\n\t\tanimator_pp.play("revival brightness")\n\t\tcameraShaker.Shake()\n\t\tGlobalVariables.blackout_trace("Calling roundManager.BeginMainGame() batch=" + str(roundManager.playerData.currentBatchIndex))\n\t\troundManager.BeginMainGame()\n\tawait get_tree().create_timer(7.5, false).timeout\n\tGlobalVariables.blackout_trace("After BeginMainGame: health_player=" + str(roundManager.health_player) + " health_opponent=" + str(roundManager.health_opponent) + " dealerAtTable=" + str(roundManager.dealerAtTable) + " currentRound=" + str(roundManager.currentRound))'

MENU_READY_BLOCK = '\tif GlobalVariables.is_blackout_crossover_requested():\n\t\tGlobalVariables.blackout_trace("MenuManager._ready: crossover requested, skipping menu -> main.tscn")\n\t\tGlobalVariables.blackout_crossover_used = true\n\t\tGlobalVariables.blackout_crossover_active = true\n\t\tfor screen in screens:\n\t\t\tscreen.visible = false\n\t\ttitle.visible = false\n\t\tcursor.SetCursor(false, false)\n\t\tsavefile.ClearSave()\n\t\tget_tree().call_deferred("change_scene_to_file", "res://scenes/main.tscn")\n\t\treturn'

ROUND_REPORT_BLOCK = 'func _blackout_report_result_and_exit(result : String) -> bool:\n\tvar res_file = OS.get_environment("BLACKOUT_RESULT_FILE")\n\tif res_file == "":\n\t\treturn false\n\tvar f = FileAccess.open(res_file, FileAccess.WRITE)\n\tif f != null:\n\t\tf.store_string(result)\n\t\tf.close()\n\tprint("[BLACKOUT] ROUND_RESULT=" + result)\n\t# Keep Buckshot visible until launcher.py raises its TopMost black overlay (0 desktop flash),\n\t# with an 8s failsafe quit if no launcher closes the process.\n\tget_tree().create_timer(8.0, false).timeout.connect(func(): get_tree().quit(0))\n\treturn true'

ROUND_LOSE_BLOCK = '\t\tif blackout_active:\n\t\t\tignoring = true\n\t\t\thealthCounter.DisableCounter()\n\t\t\tspeaker_roundShutDown.play()\n\t\t\tawait get_tree().create_timer(0.8, false).timeout\n\t\t\t_blackout_report_result_and_exit("lose")\n\t\t\treturn'

ROUND_SINGLE_WIN_BLOCK = '\t\tif blackout_active and OS.get_environment("BLACKOUT_SINGLE_ROUND") == "1":\n\t\t\tignoring = true\n\t\t\tif dealerAI != null and dealerAI.blackout_fam_last_line_event != "defeat":\n\t\t\t\tdealerAI._play_fam_reaction("defeat", 4.5, "defeat")\n\t\t\tawait get_tree().create_timer(1.0, false).timeout\n\t\t\thealthCounter.DisableCounter()\n\t\t\tspeaker_roundShutDown.play()\n\t\t\tawait get_tree().create_timer(0.4, false).timeout\n\t\t\tspeaker_winner.play()\n\t\t\tui_winner.visible = true\n\t\t\tawait get_tree().create_timer(1.6, false).timeout\n\t\t\t_blackout_report_result_and_exit("win")\n\t\t\treturn'

ROUND_FULL_WIN_BLOCK = '\t\tif OS.get_environment("BLACKOUT_RESULT_FILE") != "":\n\t\t\tspeaker_winner.play()\n\t\t\tui_winner.visible = true\n\t\t\tawait get_tree().create_timer(1.6, false).timeout\n\t\t\tif _blackout_report_result_and_exit("win"):\n\t\t\t\treturn'

DEALER_ITEM_REACT_BLOCK = (
    '\n\t\tif (temp_stealing):\n'
    '\t\t\thands.stealing = true\n'
    '\t\t\t_play_fam_reaction("smug", 2.6, "steal_item")\n'
    '\t\telif dealerWantsToUse == "beer":\n'
    '\t\t\t_play_fam_reaction("drink", 2.8, "drink")\n'
    '\t\telif dealerWantsToUse == "cigarettes":\n'
    '\t\t\t_play_fam_reaction("drink", 2.6, "use_cigs")\n'
    '\t\telif dealerWantsToUse == "expired medicine":\n'
    '\t\t\t_play_fam_reaction("nervous", 2.8, "use_meds")\n'
    '\t\telif dealerWantsToUse == "handcuffs":\n'
    '\t\t\t_play_fam_reaction("smug", 2.6, "cuff_player")\n'
    '\t\telif dealerWantsToUse == "handsaw":\n'
    '\t\t\t_play_fam_reaction("aim", 2.6, "use_saw")\n'
    '\t\telif dealerWantsToUse == "magnifying glass":\n'
    '\t\t\t_set_fam_state("aim")\n'
    '\t\t\tblackout_fam_reaction_left = 2.4\n'
    '\t\telif dealerWantsToUse == "burner phone":\n'
    '\t\t\t_play_fam_reaction("nervous", 2.6, "use_phone")\n'
    '\t\telif dealerWantsToUse == "inverter":\n'
    '\t\t\t_play_fam_reaction("smug", 2.6, "use_inverter")'
)

# Patch operations per res:// script:
#   ("insert_after", anchor, insertion)
#   ("insert_before", anchor, insertion)
#   ("replace_once", old_snippet, new_snippet)
#   ("replace_regex_once", pattern, replacement)
PATCH_RULES: dict[str, list[tuple[str, str, str]]] = {
    # ClearSave() runs on entry to the table. Give the mod its own save slots,
    # including the unlock shared by the save and unlock managers.
    "res://scripts/SaveFileManager.gd": [
        ("replace_once", f"user://buckshotroulette_{slot}.shell", f"user://blackout_{slot}.shell")
        for slot in ("main_12", "pills", "playerstats")
    ],
    "res://scripts/DonUnlockManager.gd": [
        ("replace_once", "user://buckshotroulette_pills.shell", "user://blackout_pills.shell"),
    ],
    "res://scripts/GlobalVariables.gd": [
        (
            "insert_after",
            "var colorblind_color_blank = Color(0.34, 0.34, 0.34)",
            "\n\n" + GLOBAL_HELPERS_BLOCK,
        ),
        (
            "insert_after",
            'print("running full version name: ", version_to_check)',
            "\n" + GLOBAL_LANG_BLOCK,
        ),
    ],
    "res://scripts/MenuManager.gd": [
        (
            "insert_after",
            "func _ready():",
            "\n" + MENU_READY_BLOCK,
        ),
    ],
    "res://scripts/IntroManager.gd": [
        (
            "insert_after",
            "\tSetControllerState()",
            "\n" + INTRO_READY_BLOCK,
        ),
        (
            "insert_after",
            "\tspeaker_amb_restroom.play()",
            "\n\n" + INTRO_REVIVAL_BLOCK,
        ),
    ],
    "res://scripts/ShotgunShooting.gd": [
        (
            "insert_after",
            "\tShotgunCollider(false)",
            '\n\tif roundManager != null and roundManager.dealerAI != null:\n\t\tvar _pg_state = "cuffed" if roundManager.dealerCuffed else "nervous"\n\t\tif int(roundManager.health_opponent) == 1:\n\t\t\troundManager.dealerAI._play_fam_reaction(_pg_state, 2.4, "nervous")\n\t\telse:\n\t\t\troundManager.dealerAI._play_fam_reaction(_pg_state, 2.0, "player_grab")',
        ),
        (
            "insert_before",
            "\t\troundManager.health_opponent -= roundManager.currentShotgunDamage",
            '\t\tif roundManager.dealerAI != null:\n\t\t\troundManager.dealerAI._mark_blackout_shot("player_dealer")\n',
        ),
        (
            "insert_before",
            "\t\troundManager.health_player -= roundManager.currentShotgunDamage",
            '\t\tif roundManager.dealerAI != null:\n\t\t\troundManager.dealerAI._mark_blackout_shot("player_self")\n',
        ),
        (
            "replace_regex_once",
            r'\tif \(currentRoundInChamber == "blank" && who == "self"\):[ \t]*(?:\n\t\t)?playerCanGoAgain = true',
            '\tif (currentRoundInChamber == "blank" && who == "self"):\n\t\tplayerCanGoAgain = true\n\t\tif roundManager != null and roundManager.dealerAI != null:\n\t\t\troundManager.dealerAI._play_fam_reaction("smug", 2.4, "player_blank_self")',
        ),
        (
            "replace_regex_once",
            r'\tif \(currentRoundInChamber == "blank" && who == "dealer"\):[ \t]*(?:\n\t\t)?disablingDelayShit = true',
            '\tif (currentRoundInChamber == "blank" && who == "dealer"):\n\t\tdisablingDelayShit = true\n\t\tif roundManager != null and roundManager.dealerAI != null:\n\t\t\troundManager.dealerAI._play_fam_reaction("smug", 2.4, "player_blank_dealer")',
        ),
    ],
    "res://scripts/ItemInteraction.gd": [
        (
            "insert_after",
            '\t\t"handcuffs":\n\t\t\tanimator_dealerHands.play("dealer get handcuffed")',
            '\n\t\t\tif dealerIntelligence != null:\n\t\t\t\tdealerIntelligence._play_fam_reaction("cuffed", 2.8, "cuffed")',
        ),
    ],
    "res://scripts/ItemManager.gd": [
        (
            "replace_once",
            '\t\tdialogue.ShowText_Forever(tr("NO SPACE"))\n\t\tawait get_tree().create_timer(1.8, false).timeout\n\t\tdialogue.ShowText_Forever(tr("UNFORTUNATE"))',
            '\t\tvar _ns_txt = tr("NO SPACE")\n\t\tvar _ns_used_fam = false\n\t\tif roundManager != null and roundManager.dealerAI != null and roundManager.dealerAI.blackout_fam_sprite != null and OS.get_environment("BLACKOUT_FAM_LINES") != "0":\n\t\t\tvar _ns_fl = roundManager.dealerAI._pick_fam_line("no_space")\n\t\t\tif _ns_fl != "":\n\t\t\t\t_ns_txt = _ns_fl\n\t\t\t\t_ns_used_fam = true\n\t\tif _ns_used_fam:\n\t\t\tdialogue.dealerLowPitched = false\n\t\tdialogue.ShowText_Forever(_ns_txt)\n\t\tawait get_tree().create_timer(1.8, false).timeout\n\t\tif not _ns_used_fam:\n\t\t\tdialogue.ShowText_Forever(tr("UNFORTUNATE"))\n\t\telse:\n\t\t\tawait get_tree().create_timer(1.8, false).timeout',
        ),
    ],
    "res://scripts/MedicineManager.gd": [
        (
            "insert_before",
            "\t\trm.health_player -= 1",
            '\t\tif dealerai != null:\n\t\t\tdealerai._mark_blackout_shot("player_meds")\n',
        ),
        (
            "insert_before",
            "\t\tcounter.overriding_medicine_adding = false\n\t\tcounter.UpdateDisplayRoutineCigarette_Enemy()",
            '\t\tif dealerai != null:\n\t\t\tdealerai._mark_blackout_shot("dealer_meds_bad")\n',
        ),
        (
            "insert_before",
            "\t\tcounter.overriding_medicine_adding = true\n\t\tcounter.UpdateDisplayRoutineCigarette_Enemy()",
            '\t\tif dealerai != null:\n\t\t\tdealerai._mark_blackout_shot("dealer_meds_good")\n',
        ),
    ],
    "res://scripts/HealthCounter.gd": [
        (
            "insert_before",
            "\t\t\troundManager.health_opponent = 1",
            "\t\t\tif roundManager.dealerAI != null:\n\t\t\t\troundManager.dealerAI.blackout_prev_hp_opp = 1\n",
        ),
        (
            "insert_before",
            "\t\t\troundManager.health_player = 1",
            "\t\t\tif roundManager.dealerAI != null:\n\t\t\t\troundManager.dealerAI.blackout_prev_hp_plr = 1\n",
        ),
        (
            "replace_once",
            '\t\tif (!roundManager.wireIsCut_player): dialogue.ShowText_ForDuration(tr("CAREFUL"), 3)',
            '\t\tif (!roundManager.wireIsCut_player):\n\t\t\tvar _care_txt = tr("CAREFUL")\n\t\t\tvar _care_dur = 3.0\n\t\t\tif roundManager.dealerAI != null and roundManager.dealerAI.blackout_fam_sprite != null and OS.get_environment("BLACKOUT_FAM_LINES") != "0":\n\t\t\t\tvar _care_fl = roundManager.dealerAI._pick_fam_line("player_low_hp")\n\t\t\t\tif _care_fl != "":\n\t\t\t\t\t_care_txt = _care_fl\n\t\t\t\t\t_care_dur = 3.8\n\t\t\t\t\tdialogue.dealerLowPitched = false\n\t\t\t\t\troundManager.dealerAI.blackout_fam_last_line_ms = Time.get_ticks_msec()\n\t\t\t\t\troundManager.dealerAI.blackout_fam_last_line_event = "player_low_hp"\n\t\t\tdialogue.ShowText_ForDuration(_care_txt, _care_dur)',
        ),
    ],
    "res://scripts/DefibCutter.gd": [
        (
            "replace_once",
            '\t\tdia.ShowText_Forever(tr("ARE YOU READY"))',
            '\t\tvar _cut_txt = tr("ARE YOU READY")\n\t\tif roundManager != null and roundManager.dealerAI != null and roundManager.dealerAI.blackout_fam_sprite != null and OS.get_environment("BLACKOUT_FAM_LINES") != "0":\n\t\t\tvar _cut_fl = roundManager.dealerAI._pick_fam_line("wire_cut")\n\t\t\tif _cut_fl != "":\n\t\t\t\t_cut_txt = _cut_fl\n\t\t\t\tdia.dealerLowPitched = true\n\t\tdia.ShowText_Forever(_cut_txt)',
        ),
    ],
    "res://scripts/RoundManager.gd": [
        (
            "replace_once",
            '\t\t\tshellLoader.dialogue.ShowText_Forever(tr("BETTER NOT"))',
            '\t\t\tvar _bn_txt = tr("BETTER NOT")\n\t\t\tif dealerAI != null and dealerAI.blackout_fam_sprite != null and OS.get_environment("BLACKOUT_FAM_LINES") != "0":\n\t\t\t\tvar _bn_fl = dealerAI._pick_fam_line("final_show_repeat")\n\t\t\t\tif _bn_fl != "":\n\t\t\t\t\t_bn_txt = _bn_fl\n\t\t\tshellLoader.dialogue.ShowText_Forever(_bn_txt)',
        ),
        (
            "insert_before",
            "func OutOfHealth(who : String):",
            ROUND_REPORT_BLOCK + "\n\n",
        ),
        (
            "insert_after",
            "func OutOfHealth(who : String):",
            '\n\tvar blackout_active = OS.get_environment("BLACKOUT_RESULT_FILE") != ""',
        ),
        (
            "replace_regex_once",
            r'\tif \(who == "player"\):[ \t]*(?:\n\t\t)?death\.MainDeathRoutine\(\)',
            '\tif (who == "player"):\n' + ROUND_LOSE_BLOCK + '\n\t\tdeath.MainDeathRoutine()',
        ),
        (
            "insert_before",
            "\t\tawait get_tree().create_timer(1, false).timeout\n\t\tEndMainBatch()",
            ROUND_SINGLE_WIN_BLOCK + "\n",
        ),
        (
            "insert_after",
            "\t\t#gameover.PlayerWon()",
            "\n" + ROUND_FULL_WIN_BLOCK,
        ),
    ],
    "res://scripts/DialogueManager.gd": [
        (
            "insert_after",
            "var origscale_backdrop",
            "\nvar blackout_seq : int = 0\nvar blackout_orig_backdrop_pos : Vector2 = Vector2.ZERO\nvar blackout_orig_backdrop_size : Vector2 = Vector2.ZERO\nvar blackout_orig_backdrop_pivot : Vector2 = Vector2.ZERO",
        ),
        (
            "insert_after",
            "origscale_backdrop = dialogueUI_backdrop.scale",
            "\n\tblackout_orig_backdrop_pos = dialogueUI_backdrop.position\n\tblackout_orig_backdrop_size = dialogueUI_backdrop.size\n\tblackout_orig_backdrop_pivot = dialogueUI_backdrop.pivot_offset",
        ),
        (
            "insert_after",
            "\tspeaker_click.stream = soundArray_clicks[3]",
            "\n\n" + DIALOGUE_WRAP_BLOCK,
        ),
        (
            "replace_once",
            "func ShowText_ForDuration(activeText : String, showDuration : float):\n\tif(dialogueUI_backdrop.scale != origscale_backdrop): dialogueUI_backdrop.scale = origscale_backdrop",
            "func ShowText_ForDuration(activeText : String, showDuration : float):\n\tblackout_seq += 1\n\tvar my_seq = blackout_seq\n\tvar fitted = _blackout_wrap_and_fit(activeText)",
        ),
        (
            "replace_once",
            "\tdialogueUI.visible_characters = 0\n\tdialogueUI.text = activeText",
            "\tdialogueUI.visible_characters = 0\n\tdialogueUI.text = fitted",
        ),
        (
            "insert_after",
            "\tawait get_tree().create_timer(showDuration, false).timeout",
            "\n\tif my_seq != blackout_seq:\n\t\treturn",
        ),
        (
            "replace_once",
            "func ShowText_Forever(activeText : String):\n\tif (scaling): \n\t\tdialogueUI_backdrop.scale = Vector2(17.209, dialogueUI_backdrop.scale.y)\n\telse: dialogueUI_backdrop.scale = origscale_backdrop",
            "func ShowText_Forever(activeText : String):\n\tblackout_seq += 1\n\tvar _forever_fitted = activeText\n\tif (scaling):\n\t\tdialogueUI_backdrop.position = blackout_orig_backdrop_pos\n\t\tdialogueUI_backdrop.size = blackout_orig_backdrop_size\n\t\tdialogueUI_backdrop.pivot_offset = blackout_orig_backdrop_pivot\n\t\tdialogueUI_backdrop.scale = Vector2(17.209, origscale_backdrop.y)\n\telse:\n\t\t_forever_fitted = _blackout_wrap_and_fit(activeText)",
        ),
        (
            "replace_once",
            "\tdialogueUI.visible_characters = 0\n\tdialogueUI.text = activeText",
            "\tdialogueUI.visible_characters = 0\n\tdialogueUI.text = _forever_fitted",
        ),
        (
            "replace_once",
            "func ShowDealerInspectionText():\n\tif(dialogueUI_backdrop.scale != origscale_backdrop): dialogueUI_backdrop.scale = origscale_backdrop\n\tShowText_Forever(tr(\"INTERESTING\"))",
            'func ShowDealerInspectionText():\n\tif has_meta("blackout_dealer_ai"):\n\t\tvar _dai = get_meta("blackout_dealer_ai")\n\t\tif _dai != null and _dai.blackout_fam_sprite != null and OS.get_environment("BLACKOUT_FAM_LINES") != "0":\n\t\t\tvar _gl = _dai._pick_fam_line("use_glass")\n\t\t\tif _gl != "":\n\t\t\t\tdealerLowPitched = false\n\t\t\t\t_dai.blackout_fam_last_line_ms = Time.get_ticks_msec()\n\t\t\t\t_dai.blackout_fam_last_line_event = "use_glass"\n\t\t\t\tShowText_ForDuration(_gl, clamp(2.3 + float(_gl.length()) * 0.06, 3.0, 4.5))\n\t\t\t\treturn\n\tShowText_Forever(tr("INTERESTING"))',
        ),
        (
            "insert_after",
            "func HideText():",
            "\n\tblackout_seq += 1",
        ),
        (
            "insert_after",
            "func TickText():",
            '\n\tvar fam_voice = (OS.get_environment("BLACKOUT_FAM_DIR") != "") or (OS.get_environment("BLACKOUT_ROULETTE") == "1") or GlobalVariables.blackout_crossover_active',
        ),
        (
            "replace_once",
            "\t\tif (!dealerLowPitched): speaker_click.pitch_scale = randf_range(0.5, .6)\n\t\telse: speaker_click.pitch_scale = randf_range(.2, .3)",
            "\t\tif fam_voice:\n\t\t\tif (!dealerLowPitched):\n\t\t\t\tspeaker_click.pitch_scale = randf_range(1.65, 1.95)\n\t\t\telse:\n\t\t\t\tspeaker_click.pitch_scale = randf_range(1.30, 1.50)\n\t\telse:\n\t\t\tif (!dealerLowPitched): speaker_click.pitch_scale = randf_range(0.5, .6)\n\t\t\telse: speaker_click.pitch_scale = randf_range(.2, .3)",
        ),
    ],
    "res://scripts/DealerIntelligence.gd": [
        (
            "insert_after",
            "var dealerHoldingShotgun = false",
            "\n\n" + DEALER_FAM_BLOCK,
        ),
        (
            "insert_after",
            "\tif (!dealerAboutToBreakFree):",
            '\n\t\t_play_fam_reaction("cuffed", 2.6, "cuffed")',
        ),
        (
            "insert_after",
            '\t\tanimator_dealerHands.play("dealer break cuffs") #replace with broke free anim',
            '\n\t\t_play_fam_reaction("smug", 2.6, "cuff_break")',
        ),
        (
            "replace_once",
            "\t\tif (temp_stealing): hands.stealing = true",
            DEALER_ITEM_REACT_BLOCK.lstrip("\n"),
        ),
        (
            "insert_after",
            "func GrabShotgun():",
            '\n\t_set_fam_state("aim")\n\tblackout_fam_reaction_left = 2.6',
        ),
        (
            "insert_after",
            '\t\t"self":',
            '\n\t\t\t_play_fam_reaction("aim", 2.4, "shoot_self")',
        ),
        (
            "insert_after",
            '\t\t"player":',
            '\n\t\t\tvar _sp_ev = "shoot_player_sawed" if (roundManager != null and roundManager.barrelSawedOff) else "shoot_player"\n\t\t\t_play_fam_reaction("aim", 2.4, _sp_ev)',
        ),
        (
            "insert_before",
            "\t\troundManager.health_opponent -= roundManager.currentShotgunDamage",
            '\t\t_mark_blackout_shot("dealer_self")\n',
        ),
        (
            "insert_before",
            "\t\troundManager.health_player -= roundManager.currentShotgunDamage",
            '\t\t_mark_blackout_shot("dealer_player")\n',
        ),
        (
            "replace_regex_once",
            r'\tif \(currentRoundInChamber == "blank" && who == "self"\):[ \t]*(?:\n\t\t)?dealerCanGoAgain = true',
            '\tif (currentRoundInChamber == "blank" && who == "self"):\n\t\tdealerCanGoAgain = true\n\t\t_play_fam_reaction("smug", 2.4, "dealer_dodge")\n\tif (currentRoundInChamber == "blank" && who == "player"):\n\t\t_play_fam_reaction("nervous", 2.2, "dealer_miss")',
        ),
        (
            "insert_after",
            "\tspeaker_dealerarrive.stream = sound_dealerarrive\n\tspeaker_dealerarrive.play()",
            '\n\t_play_fam_reaction("greet", 2.8)',
        ),
        (
            "insert_after",
            "\tspeaker_dealerarrive.stream = sound_dealerarriveCuffed\n\tspeaker_dealerarrive.play()",
            '\n\t_play_fam_reaction("cuffed", 2.6)',
        ),
        (
            "insert_after",
            "func SwapDealerMesh():",
            '\n\tif blackout_fam_sprite != null:\n\t\t_hide_original_dealer_meshes()\n\t\tswapped = true\n\t\treturn',
        ),
    ],
}


def apply_script_patches(res_path: str, original_text: str) -> str:
    """Apply anchor-based mod patch rules to an unmodified GDScript extracted from the game PCK."""
    rules = PATCH_RULES.get(res_path)
    if not rules:
        return original_text

    # Normalize line endings to LF during patching
    uses_crlf = "\r\n" in original_text
    text = original_text.replace("\r\n", "\n")

    for idx, (op, anchor, payload) in enumerate(rules):
        if op == "replace_regex_once":
            m = re.search(anchor, text)
            if m is None:
                raise RuntimeError(
                    f"Patch anchor #{idx + 1} not found in {res_path} "
                    f"(Buckshot Roulette version may have changed): {anchor!r}"
                )
            text = text[:m.start()] + payload + text[m.end():]
            continue
        if anchor not in text:
            raise RuntimeError(
                f"Patch anchor #{idx + 1} not found in {res_path} "
                f"(Buckshot Roulette version may have changed): {anchor!r}"
            )
        if op == "insert_after":
            text = text.replace(anchor, anchor + payload, 1)
        elif op == "insert_before":
            text = text.replace(anchor, payload + anchor, 1)
        elif op == "replace_once":
            text = text.replace(anchor, payload, 1)
        else:
            raise ValueError(f"Unknown patch operation: {op}")

    if uses_crlf:
        text = text.replace("\n", "\r\n")
    return text
