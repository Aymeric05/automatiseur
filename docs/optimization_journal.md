# Optimization journal

Daily log of the optimization loop run by Claude (scheduled task "automatiseur-optimisation",
from 2026-10-23, with no end date, until the owner pauses it). Each run reads this file first, adds
one dated entry, and keeps "Changes under evaluation" up to date. Newest entries at the top.

## Rules

The owner said (2026-10-23) that the strategy rules below are their guesses at what works best
to grow, and that the loop is free to reshape them when the evidence (our results, the big
clip channels) shows something better. Change them one at a time, with numbers, and say so in
the daily summary.

Strategy (hypotheses, may be reshaped with evidence):
- Two channels: LiveActions! = video games, PeakMoments = everything else (IRL, Just
  Chatting...). Each streamer in one whitelist, the one of their main content.
- Whitelist streamers keep priority; a standout whitelist streamer takes the day's Shorts.
- The streamer's learned score weighs much less than what the Short itself is; other
  channels never give points to a streamer.
- Learning from real results over many Shorts, never from a handful of lucky ones.
- Below a channel's top 30, nothing is kept or rendered. 10 uploads per 24 h per channel.
- Framing (what the 9:16 crop shows), hook style (white Bangers, black outline, no emoji),
  subtitles: owner preferences; change only with strong evidence, and tell the owner.

Hard limits (never change): never declare "made for kids"; never delete the owner's files,
never empty the recycle bin, never touch other projects, never reveal .env contents or tokens;
never run two instances of the app; ask the owner before anything irreversible or doubtful.

Watch every run (owner via "Redif YTB", 2026-12-16):
- COPYRIGHT FIRST: LiveActions! has 1 active copyright strike of 3 (4 Caedrel Shorts removed 2026-10-17,
  Caedrel blocked since; expires ~mid-January 2027). 3 strikes = channel deleted: report any new copyright
  removal at the top of the summary.
- "[instagram] Non envoye" in monitor.log (LiveActions! Reels on @liveactionss, since 631fa1d): report it.
- (2026-12-17) "API access blocked" (Instagram, 12-16 ~17:40) was a locked Meta developer account, new token
  installed ~18:20: resolved, do not report it. Instagram ProcessingFailedError persists despite c1baf6f: count
  them and report their share of Instagram sends.
- Since 12-16: Facebook Page "LiveActions" (facebook.py) gets the gaming Shorts ("[facebook] Publie" expected);
  TikTok gets gaming (no longer PeakMoments); "unaudited_client_can_only_post_to_private_accounts" is normal
  until TikTok approves the app.
- Per-VOD cap proposal withdrawn (2026-12-17), replaced by 3de396c (moments of one VOD compete for reserve
  places, max 15 gaming / 6 IRL per VOD) and adcc9b4 (IRL reserve 12, rank 6): measure 3de396c's effect on
  discarded renders before proposing anything else.
- "[tiktok] Non envoye : publication publique pas encore autorisee" is normal until TikTok approves the app
  (public posts only, no drafts, 13725c5): not a failure.

- (2026-12-31, owner) Peak Live Moments must publish at most 1 Short per rolling 24 h until 2027-01-15 00:00 UTC
  (shorts_upload.IRL_SLOW_UNTIL), then at most 4 again, by itself. Count them every run and report any excess. Do not
  raise it earlier or lower the quality bar without the owner. Keep the IRL tests paused meanwhile.
- (2026-12-31, owner) The old PeakMoments channel (UCwgMVBWKeJeHwIEg8NiTnUA, "[irl_old]" in the log, "irl_old" in the history)
  publishes 3 Shorts per rolling 24 h again, from the same reserve (never the same Short on both). The owner asks whether its
  Shorts end up above 600 views each: give the report's "old PeakMoments channel" line in every summary, verdict on 2027-01-15.
  Do not delete data/old_peakmoments (its tokens). Deleting Peak Live Moments is the owner's decision, not before that verdict.

## Knowledge (accumulated, per channel)

What the loop has learned and how strongly. Each line: the pattern, the evidence (number of
Shorts and channels), the date seen first and last. Strengthen, weaken or remove lines as new
evidence comes; turn a strong line into an A/B test, then into the app's default.

### LiveActions! (gaming)
- Concurrents (2027-01-02, 18 Shorts du 12-27 au 12-29, 3 streamers) : CaseOh en haut (animation sur lui 2.9x, arbre 2.2x) et en bas (achat 0.33x, Wordle 0.57x), WoW de 0.63x a 1.58x : rien de net.
  Production : sur 55 VOD analysees le 01-01 (2 chaines), 27 n'ont aucun moment admis en reserve (TheBurntPeanut 5/5, Lacy 4/4, Jasontheween 3/3), apres un trim Gemini paye pour rien : corrige.
  7 j : chat 59 pub/25 res/34 jetes (29 % jetes) vs transcript 8/3/25 (69 %), 7e releve de suite.
- Concurrents (2026-12-30, 32 Shorts du 12-21 au 12-27, 3 streamers) : hauts = Wordle CaseOh (5.3-7.3x, mais aussi 0.75-0.87x) et Sodapoppin (addon "Wuber" 4.6x),
  bas = sujets hors jeu (0.47-0.53x), message de viewer a l'ecran (0.14x). Duree 96 vs 100 s : ne separe rien. Regle anti-Wordle retiree du guide.
  Production 7 j : chat 50 pub/24 res/43 jetes (37 % jetes) vs transcript 19/5/69 (74 %), 4e releve de suite depuis le 12-26.
- Concurrents (2026-12-29, titres de 21 Shorts du 12-22 au 12-26) : Wordle CaseOh en haut (4.4-4.5x) et en bas (0.68x), bas = discussion hors jeu (voiture, steak,
  0.39-0.47x). Production 7 j : chat 76 pub/26 res/44 jetes (30 % jetes) vs transcript 26/3/70 (71 %), confirme depuis le 12-23.
- Production (2026-12-27, journal du 12-15 au 12-27) : le controle d'image figee (MAX_STILL_SHARE 0.5) ecarte 52 % des moments
  Rainbow Six admis en reserve (123 -> 59, 23 VOD) et 56 % des moments Chess (59 -> 26, 12 VOD), tous de Jynxzi ; WoW 14 % (92 -> 79).
  Ses Shorts publies en decembre font comme les autres (mediane 1007 vues contre 842, > 2000 : 6 % contre 10 %) : rien ne
  montre un gain a assouplir le controle. Piste : faire ce controle avant le trim Gemini, pour economiser des appels.
- Concurrents (2026-12-26, 28 Shorts du 12-20 au 12-25) : CaseOh en haut (Wordle 2.9-5.3x) et en bas (0.13-0.5x) : le Wordle
  n'est plus "bas" (contre la ligne du 12-23), rien de net. Production 7 j : chat 68 pub/24 res/33 jetes (26 % jetes) vs transcript
  24/6/66 (69 %) ; Rainbow Six 27/0/6, Path of Exile 2 2/8/11. Fins sur une question : 10 Shorts sur 302 en 6 j (3 %), pas de fix.
- Concurrents (2026-12-23, 56 Shorts depuis le 12-12, 7 chaines apres retrait d'une coiffeuse prise pour "buddha") : hauts = evenement
  ou echange drole (Soda otage de raid 2.4x, Vinny 4-6x), bas = annonces WoW (0.20-0.26x) et Wordle CaseOh (0.26-0.34x). Duree 62 vs 59 s.
  Production 7 j : chat 83 pub/11 res/40 jetes (30 % jetes) vs transcript 16/14/32 (52 %) ; VALORANT 16/0/5, Act Normal 1/5/10.
- Test gaming_no_text_screen_v1 lance (2026-12-15) : pas de moment ou le streamer lit/commente un texte a l'ecran
  (patch notes, annonce, post, chat). Base : 4 releves concurrents (11-28, 12-03/10, 12-13, 12-15 ; 6 chaines) ecrans
  de texte 0.11-0.54x (Hunters Are SAD 18 k, Rogues BUFFED 36 k vs CaseOh sons/Wordle 2-3.6 M) ; regle voisine gagnante
  en IRL (irl_on_camera_v1). Concurrents 12-15 : hauts = CaseOh 63-179 s, ne pas rallonger pour autant (regle du 12-11).
- Concurrents 2026-12-13 (miniatures 3 hauts/3 bas non vus) : hauts = facecam + jeu avec 1-2 mots (OH MY LAWD, YO!,
  sons de CaseOh 0.6-2.1 M) ; bas = ecran de patch notes WoW (Hunters SAD, Rogues BUFFED) et RP NoPixel (poesie, 1.1 k).
  Confirme les lignes du 12-09/12-11. Production 7 j : >40s 36 pub/13 res/129 jetes (72 %) vs 25-40s 30/11/61 (60 %),
  transcript 21/2/77 (77 %) vs chat 38/23/95 (61 %) : va dans le sens des reglages du proprietaire du 12-11 (25-45 s, chat).
- Concurrents 12-03/12-10 (27 Shorts, 2026-12-11) : hauts = son/evenement drole vu a l'ecran avec la facecam (CaseOh
  sound effects 6.5x, timing 5.1x) ; bas = annonces d'equilibrage/patch notes (Rogues BUFFED 0.25x, Hunters Are SAD
  0.12x, miniature = ecran de texte). Confirme la regle du guide du 12-09. Production 7 j : WoW 23 pub/14 res/47 jetes,
  GTA V 2/1/15 (proposition en attente). 2 des 4 derniers Shorts a 29-30 s malgre la cible 45-90 s.
- Verdict gaming_visible_event_v1 (2026-12-09) : pas meilleur (A 36 Shorts/25 VOD perf 0.3 ret 54.3 ; B 49/31 perf 0.3
  ret 55.0), retire. "Evenement visible plutot que discussion" ne change rien chez nous malgre l'ecart chez les concurrents.
- Concurrents 11-28/12-08 (42 Shorts, 6 chaines) : tiers bas = ecrans de texte/annonces (patch notes WoW 0.11-0.25x,
  "BIG Changes at Blizzard" 0.54x, rap/Spotify 0.34-0.55x) ; tiers haut = reaction a un evenement vu (timing, son,
  accident ; CaseOh 2.8-8.3x). Miniatures hits : visage en haut + jeu en action en bas ; flops : mur de texte.
  Duree tiers haut = bas (76 s) ; nos 60 derniers 43 s, sous le guide 45-90 : test gaming_full_scene_v1 lance.
- Production 7 j (2026-12-04) : Grand Theft Auto V 4 pub/4 res/64 jetes (89 % jetes depuis la fin de la semaine GTA,
  appris -0.7) vs Rainbow Six 23/6/47, WoW 21/3/37. Nos 60 derniers durent 42 s en moyenne (guide 45-90, tiers haut
  concurrents 73.5 s vs bas 61 s) : le trim raccourcit. Proposition de budget reduit pour GTA V en attente.
- Production 7 j (2026-11-29) : <25s 8 pub/3 res/22 jetes (67 % jetes) vs >40s 41/11/72, 25-40s 23/12/21 ;
  Rainbow Six 3/11/17 ; ~45 % des moments retenus jugés incomplets au trim. Pas encore assez net pour ne plus rendre <25s.
- VERDICT gaming_tight_start_v1 (2026-11-24) : B gagne (perf 0.3 vs -0.1, retention 44.2 vs 40.1, vues 969 vs
  518 ; B 31 Shorts/16 VOD, A 22/10 ; B devant chaque jour depuis le 11-21) : sujet pose en <3 s = defaut.
- Production 7 j (2026-11-24) : World of Warcraft 0 pub/3 res/10 jetes (rendus pour rien malgre +0.9 appris),
  Fortnite 3/1/7 ; GTA V 38/14/3. A surveiller apres la semaine GTA avant de couper WoW.
- Concurrents (2026-11-20, 8 chaines apres retrait de Rupert Spira, faux "buddha") : hauts = CaseOh dans un
  role ("Can CaseOh Slay As...?", 3 des 10 derniers hauts), miniature webcam + jeu avec 1 mot (SLAY!) ;
  classements dans les deux tiers. Production 7 j (semaine GTA) : source chat 11 pub/7 res/5 jetes vs
  transcript 6/17/15 ; GTA V 1/12/4. 9 VOD/23 finies sans aucun moment admis en reserve (transcription perdue).
- Concurrents (2026-11-17, 40 derniers Shorts) : hauts = le streamer reagit a un evenement sur lui
  (CaseOh prix Streamer Awards 8x, Backrooms 7.9x) ; bas = compilations/classements ("Ranking The Funniest", 0.1x).
  Miniatures hits : ecran partage visage + jeu/creature. Bruit : une chaine non gaming (Rupert Spira) dans la liste.
  Production 7 j : >40s 20 pub/21 res/35 jetes (26 %), ROB RUN 1/4/8. Coherence : fins sur une question
  nouvelle sans reponse (11-11, 11-13, 11-17) : corrige dans le code (_past_question).
- Concurrents (2026-11-13, 284 Shorts, 9 chaines) : la duree ne separe plus hauts et bas (30-180 s tous
  ~1.0x la mediane ; <30 s 2.6x mais n=10). Hauts = CaseOh qui reagit a une animation sur lui (4 des 5
  meilleurs, 20-31x), admin/RP avec un personnage connu ; bas = scene RP lente (poesie, journaux), hors
  jeu. Miniatures hits : 1 mot en *MAJUSCULES* rouge/jaune sur le visage (YO!, LANG!). Production :
  GTA V 0 publie/7 reserve/7 jetes en 7 j (poids appris -0.5), a surveiller avant de toucher.
- Coherence (2026-11-11) : 3 des 4 derniers Shorts (VOD WoW 2924025635) finissent sur une question
  sans reponse ("What is that?", "what are you putting this on?", "Dude?"). Regle ajoutee au
  prompt de trim. Gemini : Google refuse 'PerDay 20' alors que nos compteurs sont a 0-4 ;
  hypothese : les essais 503/504 (non comptes chez nous) le sont chez Google. A verifier.
- Concurrents (2026-11-09, titres 5 hauts/5 bas non vus, 3 chaines) : hauts = le streamer reagit a un
  contenu sur lui-meme (CaseOh x3 sur son animation, ~0.75-1.2M) ou clash avec une figure connue
  ("Blizzard Roasts PirateSoftware", 950k) ; bas = discussion de mecanique de niche ("Are Racials
  Homogenized"), scene RP longue (101 s), jeu solo rate. Faible (2 chaines), va avec la ligne
  interactions du 11-06.
- Coherence (2026-11-08) : les Shorts rendus le 11-06 13:34 (apres le fix split_sentences) finissent
  encore sur 1-3 mots de la phrase suivante ("And by the way, you", "Okay. Tell", "No,") - 6 des 14
  derniers, 2 chaines. Cause : la marge de rendu apres la fin (after) attrapait le debut de la phrase
  suivante. Corrige le 11-07 (vod_shorts._clip_bounds : marges limitees au silence), commite le 11-08.
- Coherence (2026-11-06) : CORRECTION des 11-04/11-05 - l'hypothese "chemin de secours sans
  Gemini" etait fausse (trim_reason n'est jamais sauve dans le manifeste, son absence ne prouve
  rien). Vraie cause commune : split_sentences laissait des bouts de phrase en minuscule ("worry.",
  "fuck?") comme phrases a part apres une pause de 1.5-6 s ; le trim (Gemini ou secours) pouvait
  y commencer/finir. Corrige (LOWERCASE_JOIN_GAP 6 s, highlights.py). Sur 3 transcripts : 26+11
  phrases en minuscule, ~75% avec pause < 6 s.
- Concurrents (2026-11-06, 296 Shorts, 9 chaines) : tiers haut 81 s median vs bas 72 s ; ~8 des
  14 meilleurs relatifs sont des interactions (NoPixel RP, invite) ; tiers bas = tops/compilations,
  lore. Miniatures hits : visage proche + 1-2 mots en gros ("LET ME COOK", "YO!"). Test
  gaming_interaction_v1 lance.
- Coherence (2026-11-05) : 1 des 4 derniers Shorts defaillant (finit sur une anticipation non
  resolue "Here we go. Here we go. Here we go", pas de chute) ; les 3 autres se terminent sur une
  reaction/chute nette. Saturation Gemini toujours tres forte aujourd'hui (7e jour de suite,
  UNAVAILABLE/RESOURCE/quota atteint dans les logs) - meme hypothese que le 11-04 (chemin de
  secours sans Gemini qui cale sur une frontiere de phrase, pas sur une conclusion de sujet), pas
  un nouveau bug de code. Toujours pas de jour calme pour trancher. 2 emplacements de test libres,
  aucune ligne de Knowledge assez forte aujourd'hui (pas d'etude concurrents, guide vieux de 6
  jours, pas encore du).
- Coherence (2026-11-04) : 2 des 4 derniers Shorts defaillants (un termine en pleine question "I
  wouldn't be able to jump boost", un autre commence en plein mot "worry." et finit en pleine liste
  de remerciements donateurs "St. Dom,") - trim_reason absent sur les deux (chemin de secours sans
  Gemini, pas le prompt "sujet complet"). Coincide avec une saturation Gemini extreme aujourd'hui
  (presque tous les modeles CLOSED, 1 seul VOD rendu/24h contre 5 hier) - probablement la cause
  (le chemin de secours ne fait que caler sur une frontiere de phrase, jamais sur une conclusion de
  sujet), pas un nouveau bug de code distinct. A reverifier un jour sans saturation avant de
  retoucher trimming.py. Dota 2 toujours tres gaspille (2 publie/3 reserve/27 abandonnes) - memes
  causes que precedemment, aucune piste neuve.
- Fix (2026-11-02, hors boucle, commit dfdf63e) : trimming reecrit pour demarrer et finir sur un
  sujet complet (debut du declencheur, fin apres reponse/chute/reaction), avec 45s de phrases
  visibles apres le moment - repond directement a la suspicion de segmentation du 11-01. Chaque
  Short garde desormais ses mots parles (spoken) ; le rapport affiche debut/fin (section
  coherence) pour verification automatique. Aucune donnee encore (aucun Short rendu avec ce champ
  depuis le commit) - a verifier au prochain run.
- Production (2026-11-02) : Grand Theft Auto V se redresse nettement (7 publies/4 reserve/15
  abandonnes) apres plusieurs semaines faibles (poids appris -0.5) - un seul jour, a confirmer
  avant de toucher le poids. Dota 2 toujours tres gaspille (3 publies/15 reserve/34 abandonnes),
  meme surveillance.
- Gemini watch (2026-10-30, 5 hits/5 flops concurrents + notre meilleur/pire + 3 controle qualite) :
  hits = accroche forte (texte+visuel) des 3 premieres secondes, 15-45s, cadrage serre
  visage+reaction avec gros sous-titres synchro, chute nette et explicite ; notre meilleur suit
  deja la formule, notre pire manque de punch (gameplay passif, texte generique). LES 3 Shorts de
  controle qualite avaient un defaut (2x fin coupee trop tot/en plein mot, 1x debut sans contexte) -
  cause reelle trouvee (trimming.py) : quand la reponse de Gemini pour un moment est rejetee ou
  absente, seule la fin etait recalee sur une phrase, jamais le debut (qui restait sur son bord
  heuristique brut, parfois en plein milieu d'une phrase). Corrige + teste (les deux chemins de
  secours recalent maintenant debut ET fin).
- Production (2026-10-29, Gemini bloque, donnees seules) : Shorts 25-40s quasi tout perdus (1
  publie / 69 produits, 9 en reserve, 59 abandonnes), meme sens que le test gaming_length_v1 en
  cours. GTA V toujours faible (3 publies / 34 rendus, coherent avec le -0.6 appris) - a surveiller
  encore, slots de test pleins.
- Production (2026-10-30) : memes signes, 25-40s toujours tres perdant (4 publies/8 reserve/60
  abandonnes), va dans le sens du test gaming_length_v1 en cours (fenetres qui se chevauchent,
  pas une preuve independante de plus). World of Warcraft repris : 5 publies/6 reserve/9 abandonnes
  (etait 13 rendus/0 garde la semaine du 26/10) - ligne "fully wasted" retiree, plus un probleme.
- Their hits (top third, 10 channels, 96 Shorts) vs flops: titles ~40 chars, 25% with emoji;
  ours 45 chars, 76-88% with emoji. Lengths: theirs median ~74 s (long Shorts up to 3 min), ours 31 s.
  (2026-10-23)
- Weekly guide: start at the heart of the action, one strong event, cut right after the climax,
  understandable without the game's lore. (2026-10-23)
- Gemini watch (5 hits vs 5 flops, UChCE_tZPaGv80-dH4kMY_Qg/CaseOh/NoPixel channels): hits = banner
  hook top of screen, strong emotion in the first seconds (rage/laugh/punchline), one tight fast-cut
  moment; flops = slow scripted RP, passive gameplay, no real stake. Test started: shorter titles,
  less emoji (gaming_title_style_v1). (2026-10-23)
- Gemini watch (2026-10-24, our 3 latest Shorts + our 2 extremes vs 5 hits/5 flops): confirms
  immediate hook + fast-cut rhythm; no ending/start/framing defect found (the 2026-10-23 fix holds).
  Test started: longer Shorts (gaming_length_v1), per the length gap below.
- Gemini watch (2026-10-25, 5 hits/5 flops vs our best/worst + 3 quality-check Shorts): confirms
  immediate hook + fast context + dynamic cuts = hits, flat slow intros = flops. 2 of 3
  quality-check Shorts had a defect again (cut mid-sentence, no context at start). Bug found and
  fixed (trimming.py): the hard 58 s cap rejected Gemini's longer bounds for the gaming_length_v1
  test (ideal 45-90 s), falling back to un-recut heuristic bounds. Cap now follows the test's
  ideal_seconds.
- Production: Dota 2 wasted two weeks running (2026-10-26: 14/17 dropped; 2026-10-27: 22/29
  dropped) but the 7-day windows overlap heavily - not independent proof yet, still watching.
  (2026-10-28; absent from the 2026-10-30 top groups, sample too thin to update) Reversed on
  2026-10-31 (2 publies/12 reserve/6 abandonnes sur 20) - ligne cloturee, plus un probleme.
- Gemini watch (2026-10-26, 5 hits/5 flops vs our best/worst + 3 quality-check Shorts): confirms
  immediate hook + fast cuts = hits. The 3 quality-check Shorts ALL had the same defect again
  (cut mid-word/mid-sentence) despite the 2026-10-25 fix. Real cause found (vod_pipeline.py,
  trimming.py): when Gemini's trim call fails outright (quota, network), the VOD's moments kept
  their raw, un-snapped heuristic end entirely - and separately, when Gemini only snapped a
  moment's end (no usable start), the next step crashed the whole VOD on a missing "start" key
  (log: "KeyError('start')", 3x on VOD 2907583164). Both fixed: a failed trim call now still
  snaps every end to a sentence boundary; the crash can no longer happen.
- Production (2026-10-31, quota Gemini epuise, donnees seules) : Fortnite tres gaspille (3
  publies/1 reserve/18 abandonnes sur 22) - un seul jour, fenetre a confirmer avant d'agir.
- Gemini watch (2026-11-01, 5 hits/5 flops concurrents + notre meilleur/pire + 3 controle
  qualite) : hits = accroche visuelle/reaction forte <3s, rythme dynamique 30-60s, chute nette ;
  flops = pas d'accroche, contexte long/confus, duree etiree, fin plate. Notre meilleur proche
  des hits, notre pire rejoint les flops (accroche confuse, manque de contexte). 2 des 3 Shorts
  de controle qualite avaient un defaut (fin coupee en plein mot/son coupe net ; fin au mauvais
  moment) - meme classe de bug que les 3 correctifs precedents (10-25/26/30) ; code revu
  (trimming.py) sans trouver de nouvelle faille dans les chemins de secours - suspicion
  maintenant sur la segmentation en phrases de la transcription elle-meme (hors de portee d'un
  correctif de trim), a confirmer.
- Verdict A/B gaming_title_style_v1 (2026-11-01, seuil atteint : A n=31/vods=13, B n=21/vods=9) :
  retention B 66.5 vs A 64.4 (ecart trop faible), perf egal - pas clairement meilleur, test
  retire, titres inchanges. Nuance la ligne "concurrents titres courts/peu d'emoji" ci-dessus :
  la correlation ne se confirme pas chez nous en A/B.
- Verdict A/B gaming_length_v1 (2026-11-01, seuil atteint : A n=26/vods=9, B n=22/vods=11) :
  retention B 69.3 vs A 61.7 (+7.6 pts), perf egal - B (45-90s) devient le defaut du code pour
  gaming (experiments.py DEFAULTS), test retire. Coexiste avec le poids appris negatif pour
  length=>40s (signal different : classement predictif vs retention mesuree) - a surveiller.
- Gemini watch (2026-11-01 soir, quota quasi epuise - seul flash-lite-latest disponible) : 5
  flops concurrents (aucun hit non-vu disponible) + notre meilleur/pire + 3 controle qualite :
  flops = debut calme, plan fixe long, sujet sans impact visuel immediat ; notre meilleur
  (d_epm9yXRAE) colle au patron des hits deja connus (suspense immediat, chute nette), notre pire
  (gXkhw-Aatls) demarre lentement comme les flops. AUCUN defaut sur les 3 Shorts de controle
  qualite - 1ere fois depuis le 25/10 (4 runs avec defaut avant) ; a confirmer un 2e jour avant de
  clore la piste "segmentation de la transcription" suspectee le 11-01.
- Production (2026-11-01 soir, meme jour que l'adoption du defaut 45-90s) : len=<25s publie bien
  (6pub/3res/15drop) et Grand Theft Auto V aussi (7pub/4res/15drop), ce qui va a l'encontre du
  defaut tout juste adopte - un seul jour juste apres le changement (les Shorts en cours de
  pipeline suivent encore l'ancien reglage), pas une preuve independante, a resurveiller demain.

- Production (2026-11-14, Shorts des 7 derniers jours) : World of Warcraft rend beaucoup pour peu de
  publies (5 pub / 20 reserve / 18 jetes) contre Fortnite 16/3/13 ; ROB RUN 0/2/7 ; source emotion
  1/9/3. Points appris fortnite +1.3, LoL +1.6. A suivre : si WoW reste <15 % publie une semaine de
  plus, proposer un budget de clips reduit pour WoW.
  2026-11-15 : WoW 12 pub / 15 res / 29 jetes (21 % publie), Fortnite 12/9/12 (36 %), ROB RUN 0/2/7,
  emotion 1/6/6. WoW remonte un peu ; on garde la surveillance.

- Verdict A/B gaming_interaction_v1 (2026-11-16, seuil atteint : A n=33/vods=9, B n=20/vods=8) :
  perf A 0.6 vs B 0.3, retention 53.5 vs 53.9 - B pas meilleur, test retire, selection inchangee.
  Affaiblit la ligne concurrents "interactions" (11-06/11-09) : ne se confirme pas chez nous.
- Production (2026-11-16, 7 j) : Fortnite 14 pub/5 res/14 jetes (42 %), WoW 9/15/19 (21 %), ROB RUN
  0/3/7 (0 publie en 7 j, 3e jour), len=25-40s 7/6/4 (41 %) vs >40s 18/23/39 (22 %). 14 des ~40 VOD
  traitees (2 chaines) finissent "aucun moment assez bon pour la reserve" apres l'appel Gemini (pre-gate
  au score maximal) : piste = pre-gate plus realiste, a chiffrer avant d'y toucher.

- Production (2026-11-18, 7 j) : Fortnite 14 pub/3 res/14 jetes (45 %), WoW 8/8/11 (30 %), Deadlock
  3/8/4, ROB RUN 0/4/7 (0 publie, 5e releve de suite) ; len <25s 5/2/7, 25-40s 6/9/5, >40s 17/17/28.
  Le log "Selection Gemini X/25" compte les moments restants apres l'entonnoir (admis en reserve),
  pas ce que Gemini garde : pas de perte a la selection (piste du 11-17 close).
- Coherence (2026-11-18) : 3/4 bonnes ; 1 debut sur un fragment ("One proc. Oh, the gorilla's...").
  Debuts en plein sujet : 2/4 le 11-16, 1/4 le 11-18 - en baisse depuis le garde-fou du 11-16.
- 2026-11-19 : coherence 3/4 (4 Shorts WoW d'une VOD de discussion "exploit/ban") ; 1 de 85 s finit sur
  "Yeah, do you?" (question isolee, garde-fou _past_question en place). Concurrents : 5 hauts = CaseOh
  (reaction a son animation, 0.9-1.5M), bas = classements CaseOh (300-440 vues) ; miniatures hits = visage
  + 1 mot rouge/rose ("SLAY!"), bas = liste numerotee en overlay. Confirme les lignes 11-13/11-17.

- Concurrents (2026-11-28, 8 chaines, publies depuis le 11-20) : tiers haut = un evenement vu en jeu avec son
  resultat (PVP zone 6.9x, passager eclate 3.8x, Waffle House 4.4x), tiers bas = reaction a une fin/cinematique
  (0.18x), systemes de jeu/drama (0.36-0.51x), conduite (0.79x) ; duree egale (90 vs 89 s). Miniatures hauts =
  scene de jeu + gros texte d'evenement, bas = webcam + question. -> test gaming_visible_event_v1.
- Concurrents (2026-12-16, 8 chaines, 74 Shorts depuis le 12-02) : tiers haut = reaction a un son/timing/evenement
  vu en jeu (CaseOh son 16.5x, timing 9.9x ; Soda WoW flag pass 2.5x, 27-34 s), bas = horreur sombre, conduite,
  classement "Ranking ... Moments", infobulle d'objet (0.6-0.85x). Duree haut 88 vs bas 80 s (pas un levier).
- Production (2026-12-16, 7 j) : src=chat 57 pub / 77 jetes, src=transcript 9 / 43 (16 % publies) ; LoL (appris
  +1.5) 3 pub / 23 jetes dont 17 d'une seule VOD Bausffs le 12-11 : rendre 18 Shorts d'une VOD depasse les
  10 envois/jour, le surplus vieillit et sort du top 30. Piste : plafonner les rendus par VOD (a mesurer).

### PeakMoments (irl)
- Concurrents (2027-01-02, 27 Shorts du 12-27 au 12-29) : hauts = Asmongold (3-9.8x, visage + video ou image commentee), bas = Hasan politique (0.05-0.25x, sauf un a 1.7x)
  et Kai Cenat qui ouvre des cadeaux (0.12-0.19x, 8-12 s, sans chute) : confirme 12-23 et 12-30. Production 7 j : Just Chatting 24 pub/12 res/46 jetes (56 % jetes).
- Concurrents (2026-12-30, 57 Shorts du 12-21 au 12-27) : hauts = Asmongold (3-26x) et Kai Cenat sur place (3-12x, 14-30 s), bas = Asmongold (0.3-0.5x), Hasan politique
  et invite assis (0.13-0.34x). Duree 45 vs 53 s. Production 7 j : Just Chatting 20 pub/8 res/55 jetes (66 % jetes).
- Concurrents (2026-12-29, titres de 45 Shorts du 12-22 au 12-26) : hauts = Asmongold (15-26x) et Kai Cenat et sa Lambo (12x), bas = Asmongold (0.3-0.5x) et invites assis de
  Hasan (0.16-0.37x). Production 7 j : Just Chatting 28/9/70 (65 % jetes), emotion 3/2/11, chat 2/2/12.
- Concurrents (2026-12-26, 45 Shorts du 12-20 au 12-25) : Asmongold qui commente une image en haut (3-24x) ET en bas (0.29-0.46x),
  meme cadrage sur les miniatures : ce format ne separe rien. Bas = Hasan politique (0.12-0.37x), confirme. Production 7 j :
  Just Chatting 24 pub/11 res/68 jetes (66 % jetes) ; emotion 3/1/11, chat 2/1/11 : va dans le sens des deux tests en cours.
- Concurrents (2026-12-25, 36 Shorts du 12-18 au 12-23) : 6 des 7 hauts = Asmongold qui commente une image ou une video (2.2-20.7x, 28-64 s), bas = Hasan
  politique/preuve (0.11-0.38x, 83-121 s). Une seule chaine : affaiblit "commentaire assis = bas", ne prouve pas l'inverse.
- Concurrents (2026-12-23, 73 Shorts depuis le 12-12, 5 chaines) : hauts = echange avec une personne a l'image (Kai Cenat et acteurs
  2-9x, 15-24 s ; Hasan/Tamara 8x), bas = lecture d'un communique, decor, cadeau sans chute (0.08-0.32x). Duree 33 vs 48 s.
  Production 7 j : Just Chatting 44 pub/10 res/89 jetes (62 % jetes) ; 26 rendus pour 4 publications/jour : remesurer hors rafale.
- 2026-12-21 : Peak Live Moments (depuis 12-17) distribuee normalement : 20 Shorts, vues a 3 j mediane ~1140 (6 mesures),
  1000-2900 vues pour la plupart, 3 a 1-5 vues. 13/20 HasanAbi. Tests IRL relances en v2 (emotion seule, chat seul).
- 2026-12-15 : 3 des 4 derniers Shorts = HasanAbi qui lit/commente l'actu (veto climat, tweet G20, titre "compares to
  Jesus") malgre les regles par defaut "pas de lecture/politique". Concurrents 12-15 : hauts 13-47 s, scene a plusieurs
  (Kai Cenat Thanksgiving 6.5 M, Joe vs Ronaldo 1.9 M) ; bas 75-131 s, Hasan politique/statement (2-5 k). A suivre :
  si ca continue, proposer au proprietaire une regle plus dure pour les VOD de commentaire.
- Test irl_no_chat_v1 lance (2026-12-13) : moments reperes par le chat seul non rendus (B, reglage skip_chat). Base :
  poids appris source=chat -0.8/-0.7/-0.6/-0.6 du 11-13 au 12-13 (un mois), 7 j : 10 pub/3 res/9 jetes.
  Concurrents 12-13 (miniatures 3 hauts/3 bas) : hauts = visage + scene/geste, legende courte (Burger EVIL 1 M, Joe vs
  Ronaldo 0.6 M) ; bas = Hasan qui lit un communique/politique (2-4 k), titres longs. Confirme irl_on_camera.
- Test irl_no_emotion_v1 lance (2026-12-12) : moments reperes par l'emotion vocale seule non rendus (B). Base :
  source=emotion -0.5, emotion=crying -0.6 (poids appris), emotion = source la plus publiee (49 %) ; meme constat
  du proprietaire sur LiveActions! (12-11, mediane 628 vues, aucun hit). Coherence 12-12 : 2/4 debuts en plein sujet
  ("And the back of the hairdryer...", "That'd be really funny...", meme VOD 2955857252) ; transcript supprime,
  cause non verifiable : a surveiller (un "And" aurait du remonter via _settled_start).
- Production 7 j (2026-12-11) : source emotion la plus publiable (25 pub/3 res/27 jetes, 49 %) mais poids appris
  source=emotion -0.5, emotion=crying -0.6 : publiee mais vue mal. Concurrents 12-03/12-10 (49) : pas de signal net
  (politique en haut 5.5x et en bas 0.20x). Coherence : debut sur "Also, ..." (mot de liaison ajoute) ; "Yeah, yeah ..."
  en reponse 1 fois (a surveiller).
- Verdict irl_on_camera_v1 (2026-12-09) : B gagne (B 35 Shorts/12 VOD perf -0.3 ret 61.6 ; A 53/20 perf -0.4 ret 49.3) :
  "ce qui compte se passe a l'image, pas de lecture de post/article/chat" est la regle par defaut (experiments.py DEFAULTS).
- Production 7 j (2026-12-09) : source emotion 23 pub/8 res/26 jetes (46 % jetes) vs transcript 53/19/105 (59 %) ;
  <25s 64 % jetes. Concurrents 11-28/12-08 (60 Shorts) : duree tiers haut 45 s = bas 48 s, sujets melanges (pas de
  signal net). Pas de nouveau test irl aujourd'hui (aucune ligne assez forte) ; emplacement libre.
- Coherence (2026-12-04) : un debut sur une replique ("Well, ...") commence en plein echange ; "Well" ajoute aux
  mots de liaison (_settled_start). 3/4 Shorts d'une meme VOD a debut/fin discutables, cas d'une seule VOD.
- Production 7 j (2026-11-29) : Just Chatting 61 pub/25 res/76 jetes ; <25s 27/13/32, 25-40s 31/9/36, >40s 12/3/9 ;
  source chat 9/1/6. Aucune famille toujours jetee : rien a couper.
- Concurrents (2026-11-20, 6 chaines) : tiers haut 38 s vs bas 31 s (la duree seule ne separe plus) ;
  hauts = visage + 1 mot (BREATHE), bas = politique Hasan, overlays d'actualite. Production 7 j : <25s
  6 pub/5 res/1 jete. Coherence : debuts sur un mot de liaison ("And that's how...", 11-20) corriges
  (_settled_start). 0 Short IRL rendu en 24 h (file prise par GTA, attendu cette semaine).
- Concurrents (2026-11-17, 40 derniers) : hauts = reaction a un evenement/drama (Streamer Awards, H3, 5-13x) ;
  miniatures hits = deux visages ou visage + scene, flop = overlay de chat. Production 7 j : >40s 1 pub/11 res/7 jetes
  (5 %), <25s 5/5/3 (38 %) ; chat 2/9/5. Verdict irl_dialogue_v1 (2026-11-17) : B pas meilleur (perf -0.4 = -0.4,
  retention 47.7 vs 63.0), retire. Test irl_short_v1 (15-25 s) lance.
- Concurrents (2026-11-13, 215 Shorts, 7 chaines) : 6 des 7 meilleurs = Speed (17-50 s, action physique
  ou emotion forte, 19-36x) ; bas = politique (Hasan midterms, gouverneur 0.23x), clips sans sujet ("WTF",
  "HOLYY"). Miniatures : visage + 1 mot *REVENGE*/*CAUGHT 4K*. Production : source chat 1 publie/4/5 jetes
  en 7 j, poids appris -0.8 : moments du chat peu rentables, idee de test si un slot se libere.
- Coherence (2026-11-11) : 2 des 4 derniers (VOD 2924221579) coupent en pleine scene ("You live
  here? Yeah.", "Uh-oh! No!") ou commencent en plein echange. Meme regle de trim ajoutee.
  Production : 0 Short irl jete en 7 j (tout entre en reserve), Just Chatting 11 publies.
- Concurrents (2026-11-08, miniatures 5 hauts/5 bas non vus) : hauts = Speed, histoire emotionnelle
  (pere mort, vengeance, "caught in 4K"), miniature = image du pic + 1 mot "*REVENGE*" ; bas =
  commentaire assis (Asmongold Reddit/societe). Confirme la ligne du 11-06. Test irl_cold_open_v1 lance.
- Production (2026-11-08) : 8 des 10 publies en 24 h viennent d'une seule VOD politique de HasanAbi
  (poids appris -0.5, politique = tiers bas chez les concurrents) faute d'autres VOD rendues (0/24 h).
- Cold open on PeakMoments: the learned points say -0.4 with it, +0.3 without (2026-11-06), while it
  works on LiveActions!. The owner wants MORE evidence before removing it on PeakMoments: run it
  as an A/B test (cold_open: false on half the VODs) when an irl slot frees up, decide with the
  usual bar (20+ measured per variant, 6+ VODs), and look at whether the big IRL clip channels
  open on the climax (thumbnails/titles of their top Shorts): do as they do. (2026-11-06)
- Coherence (2026-11-06) : 3 des 4 derniers Shorts defaillants, dont 2 qui commencent sur un bout
  de phrase en minuscule ("not.", "a new one?") et finissent en pleine phrase ("I walked in and",
  "I mean, look"). Meme cause que gaming (split_sentences, pas la saturation) - corrige 11-06.
- Concurrents (2026-11-06, 214 Shorts, 7 chaines) : tiers haut 41 s median vs bas 31 s, mais nos
  propres chiffres disent l'inverse (<25s +0.7, >40s -0.8, A/B longueur perdu) : on garde 15-30 s.
  Tiers bas = politique/actualite/talking heads (Hasan, Trump ; reconfirme 11-12, midterms 0.19-0.26x) ; hits = Speed/Kai, action
  physique, dialogue. Miniatures hits : visage + 1 mot ("REVENGE", "CRASHEDOUT").
- Coherence (2026-11-05) : 2 des 4 derniers Shorts defaillants (un coupe en plein mot "Hold on,
  my iMessages off... Hold on. All", un autre finit sur une question posee aux viewers sans
  reponse "What is your wing stop order? Tell the viewers") ; les 2 autres concluent proprement.
  Meme hypothese que gaming aujourd'hui : saturation Gemini (7e jour de suite), pas une rechute du
  fix split_sentences du 11-03. irl_dialogue_v1 toujours a 0 mesure. 1 emplacement de test libre,
  rien d'assez fort (pas d'etude concurrents ce run).
- Coherence (2026-11-04) : 1 des 2 derniers Shorts coupe en pleine phrase ("...to fucking
  November", trim_reason absent, chemin de secours). L'autre conclut proprement (chute "go get a
  forklift"). Meme hypothese que gaming aujourd'hui : saturation Gemini extreme (1 VOD rendu/24h),
  pas une rechute du fix split_sentences du 11-03 - a confirmer un jour sans saturation.
- Bug trouve et corrige (2026-11-03) : 2 des 3 derniers Shorts (coherence du rapport) se coupent
  en plein mot/pensee ("...I was becoming like", "...Some") malgre le trimming "sujet complet" du
  11-02 - 6e occurrence de ce defaut depuis le 10-25 malgre 3 correctifs trim deja faits. Cause
  reelle trouvee dans split_sentences (highlights.py) : une phrase sans ponctuation finale
  (hesitation, silence qui traine en plein milieu d'une idee) coupait une nouvelle "phrase" des
  qu'une pause depassait 1.5s, meme si le locuteur n'avait pas fini sa pensee - le trim/Gemini
  s'arrete alors sur cette fausse frontiere. Corrige (SENTENCE_JOIN_GAP reste 1.5s pour une phrase
  deja ponctuee, mais une phrase inachevee tolere une pause jusqu'a 4s) + teste. A confirmer sur le
  controle qualite de demain.
- Verdicts A/B (2026-11-03, seuil atteint pour les deux) : irl_title_style_v1 (A n=42/vods=7,
  retention 64.2 ; B n=24/vods=8, retention 43.9) et irl_length_v1 (A n=27/vods=7, retention 53.0,
  perf 0.3 ; B n=23/vods=6, retention 53.7, perf 0.0) - aucun des deux B pas clairement meilleur,
  tests retires, reglages A inchanges. 2 emplacements de test liberes.
- Nouveau test (2026-11-03) : irl_dialogue_v1 - favorise un moment avec dialogue/invite et chute
  claire, evite le solo silencieux, d'apres la ligne ohnepixel du 2026-10-27 (ses Shorts a 2-14M
  vues vs 60-80k pour les faibles) jamais testee jusqu'ici, slot desormais libre.
- Fix (2026-11-02, hors boucle, commit dfdf63e) : meme reecriture du trimming que gaming
  (debut/fin sur sujet complet) ; a verifier au prochain run des que des Shorts avec le champ
  "spoken" seront rendus.
- Gemini watch (2026-10-30, 5 hits/5 flops concurrents + notre meilleur/pire + 2 controle qualite) :
  hits = accroche immediate (<2s) pile sur l'element declencheur, 15-30s, montage dynamique
  (effets/zooms), chute nette juste apres la resolution, titres emotionnels/intrigants ; notre
  meilleur colle a la formule (Kai Cenat), notre pire fait pire que les flops concurrents (efface le
  streamer derriere un extrait d'anime brut). 1 des 2 Shorts de controle qualite avait le meme
  defaut qu'en gaming (fin coupee trop tot) - meme cause, meme correctif (trimming.py).
- Production (2026-10-29, Gemini bloque, donnees seules) : Just Chatting tire toujours l'essentiel
  des Shorts publies (9/30) ; les Shorts <25s n'ont aucun abandon (6 publies/6 reserve/0 abandonne,
  12 produits) - meilleur taux de reussite de toutes les longueurs, a surveiller face au test
  irl_length_v1 (qui pousse vers plus long).
- ohnepixel (owner's reference, Shorts at 2-14M views vs his weak ones at 60-80k, watched by
  Gemini 2026-10-27): webcam on top ~35-40%, screen under it (now the app's split layout), text
  at the seam, 1-3 big words per subtitle line, speech from the first frame, no pauses (jump
  cuts); hits = guest/voice-chat dialogue, lore stories, trolling with a payoff; weak = solo
  walkthroughs, silent moments, chaos without a story. Candidate tests: favor dialogue with
  guests; cut the silences. (2026-10-27)
- Their hits (6 channels, 58 Shorts) vs flops: hits ~28 s vs flops ~23 s; titles ~32 chars,
  60% emoji; ours 45 chars, 93% emoji, 31 s. (2026-10-23)
- Weekly guide: open on the key line or question, very expressive moments, cut right after the
  punchline, avoid moments needing long political or narrative context; ideal 15-25 s. (2026-10-23)
- Top Shorts of Kai Cenat Live / Hasanabi Clips use word-by-word subtitles in the middle (see
  proposal). (2026-10-23)
- Gemini watch (5 hits vs 5 flops, Kai Cenat/theGrefg/SNL UK-adjacent channels): hits = punchy
  visual/sound hook in the first second, context in under 3 s (split-screen, captions), climax at
  15-35 s; flops = no hook, long monologue explanations (>40 s), static shot. Test started: shorter
  titles, less emoji (irl_title_style_v1). (2026-10-23)
- Gemini watch (2026-10-24, our 3 latest Shorts + our 2 extremes vs 5 hits/5 flops): confirms
  immediate hook + fast rhythm; no ending/start/framing defect found. No new test: no line strong
  enough yet beyond the running one.
- Gemini watch (2026-10-25, 5 hits/5 flops vs our best/worst + 3 quality-check Shorts): confirms
  short duration, hook + context in the first seconds, clean endings on hits; flops run long with
  a weak start. No defect on any of our 3 quality-check Shorts. No new test: title test still at
  0 measures, no new line strong enough.
- Production: Just Chatting drives almost all published IRL Shorts (14/34 rendered this week);
  Fortnite mostly discarded (1 published of 8) but sample too small to act on yet.
- Gemini watch (2026-10-26, 5 hits/5 flops vs our best/worst + 3 quality-check Shorts): confirms
  hook + context in the first seconds, clean endings on hits; one of our 3 quality-check Shorts
  had desynced subtitles (single occurrence, not a pattern yet). Competitors refreshed today: top
  third of 6 channels now 45 s vs bottom third 33 s vs ours 30.6 s - same direction as the
  2026-10-23 reading (28 s vs 23 s), on the 2nd free test slot. Test started: longer Shorts,
  30-50 s (irl_length_v1).
- Production (2026-10-31, quota Gemini epuise, donnees seules) : Just Chatting toujours
  dominant (21 publies/17 reserve/14 abandonnes), longueur >40s se tient bien (7 publies/10
  reserve/8 abandonnes) - va dans le sens du test irl_length_v1 en cours.
- Gemini watch (2026-11-01, 5 hits/5 flops concurrents + notre meilleur/pire + 3 controle
  qualite) : hits = accroche choc/son fort <2s, contexte instantane (texte/visuel), 15-30s,
  forte intensite emotionnelle, chute nette ; flops = monologues lents, pas de punchline, fin
  monotone. Notre meilleur colle aux hits (P7Jp8979Qjo), notre pire rejoint les flops (moment
  long et monotone). LES 3 Shorts de controle qualite avaient le meme defaut (fin coupee trop
  tot/en plein mot) - 4e+ occurrence malgre 3 correctifs (10-25/26/30), meme constat qu'en
  gaming aujourd'hui (voir Knowledge gaming) : suspicion sur la segmentation en phrases de la
  transcription plutot qu'un chemin de code non corrige.
- Gemini watch (2026-11-01 soir) : impossible, le quota du jour s'est epuise pendant l'appel
  gaming (seul flash-lite-latest restait, un seul appel) - aucune analyse video IRL ce run.
  Verdicts A/B : irl_title_style_v1 toujours sous le seuil (B n=17/vods=6, <20 mesures) ;
  irl_length_v1 toujours sous le seuil (A vods=5, <6 VOD) - rien a trancher, 2 slots pleins.

- Production (2026-11-14, 7 jours) : source chat 3 pub / 2 reserve / 10 jetes (et point appris
  source=chat -0.7), transcript 21/22/16, emotion 6/2/2. Les moments du chat sont surtout rendus pour
  rien : candidat a reduire (budget ou regle de selection) si ca se confirme.
  2026-11-15 : confirme, chat 3 pub / 4 res / 11 jetes (17 % publie), point appris source=chat -0.6.
  Premier test a lancer quand un slot IRL se libere (regle de selection : pas de moment du seul chat
  sans parole claire). Longueur : nos Shorts IRL 38.5 s (guide 15-30, top concurrents 29 s) et points
  appris <25s +0.6 / >40s -0.6 : le trim depasse le guide ; second candidat de test.
- Production (2026-11-16, 7 j) : Just Chatting 35 pub/26 res/21 jetes ; len=25-40s 19/8/11 (50 %),
  <25s 7/8/4, >40s 11/11/11 (33 %) ; source chat 4/6/6 (25 %) vs transcript 29/17/17 (46 %), coherent
  avec les points appris (source=chat -0.7, length=>40s -0.7). Concurrents : tiers haut 28 s vs bas 31 s,
  nous 37 s ; titres 34 vs 38.5 caracteres, nous 49.

- Production (2026-11-18, 7 j) : Just Chatting 19 pub/26 res/15 jetes ; source chat 5/7/5 (29 %) vs
  transcript 13/15/11 (33 %) : l'ecart chat se resserre. len >40s 4/7/7 (22 %) reste le pire.
- irl_cold_open_v1 (2026-11-18, seuil atteint : A n=31/vods=9, B n=35/vods=7) : retention B 68.2 vs
  53.4 mais perf -0.4 vs -0.3 et vues 4 vs 7 : mitige, pas "clairement meilleur" sur les deux, on attend.
- Coherence (2026-11-18) : 3/4 bonnes, Shorts de 18-25 s ; 1 debut en plein sujet ("In the middle of
  the ball too...").
- Verdict irl_cold_open_v1 (2026-11-19, A n=37/9 VOD, B n=37/7 VOD) : retention B 69.2 vs 57.8 mais perf
  -0.4 vs -0.3 et vues 5 vs 9, 3e releve de suite dans ce sens : pas clairement meilleur, test retire,
  cold open garde. A retenir : sans cold open la retention monte (+11 pts) mais pas la diffusion.
- 2026-11-19 : coherence 4/4 correctes (16-33 s, chutes nettes) mais les 4 = monologues politiques de
  HasanAbi (meme VOD) malgre la regle par defaut anti-politique ; chez les concurrents les 5 bas = Hasan
  politique 60-110 s (3-8k vues), les 5 hauts = Speed emotion/evenement 18-50 s (1.1-1.9M). Cause probable :
  peu de VOD rendues (9/24 h), la reserve se remplit avec ce qui reste.
- Verdict irl_short_v1 (2026-11-28, A n=29/9 VOD, B n=45/10 VOD) : perf -0.3 = -0.3, retention A 70.9 vs B
  65.6 : pas meilleur, retire. Avec irl_length_v1 (perdu) : la duree seule n'est pas le levier en IRL.
- Concurrents (2026-11-28, 6 chaines, depuis le 11-20) : tiers bas = lecture de declarations/posts/actu (Ethan
  Klein 0.07x et 0.13x, Trump IA 0.16x, CIA 0.18x), tiers haut = invite ou scene vue (Mandy 7.3x, wingman
  3.5x) ; duree haut 64 s vs bas 45 s. -> test irl_on_camera_v1.
- Concurrents (2026-12-16, 5 chaines, 86 Shorts depuis le 12-02) : tiers haut = duo dans la meme piece, animal,
  action physique (8-48x), reaction de Hasan a une personne vue a l'image (4-5x) ; bas = lecture d'article, de
  commentaires "@..." ou soundboard (0.4-0.6x). Confirme irl_on_camera_v1.
- Miniatures (2026-12-17, 61 Shorts de 5 chaines depuis le 12-09) : hits (19-47 s, 12-52x) = streamer plein cadre
  avec une legende courte qui pose la premisse au milieu ("Proof Burger is Evil", "Joe's Chat vs Ron's Chat") ;
  bas = facecam + jeu en ecran partage (0.11x). Hasan : reaction a une personne (6-9x) > lecture politique (0.22x).

## Waiting for the owner

Risky or doubtful actions are never done directly: the loop writes them here (what, why with
numbers, risks, how to undo) and in its daily summary. The owner answers by writing OK or NON
at the start of the line (or tells Claude); the next run applies the OK ones, drops the NON
ones, and moves them to the entries.

## Changes under evaluation

| Since | Change | Expected effect | Metric to watch | Verdict |
|---|---|---|---|---|
| 2027-01-02 | Reserve check before the trim (vod_pipeline._any_could_enter_reserve): a VOD none of whose moments could enter a reserve, whatever their final length and channel, stops before the trim and framing requests | up to ~27 trim requests a day saved (27 of 55 VODs on 2027-01-01), keys last longer, more VODs analysed | "avant le trim" against "pour entrer dans une reserve" in the log, hour the keys close, VODs completed per 24 h | pending |
| 2026-12-31 | Peak Live Moments 4 -> 1 upload a day until 2027-01-15 (owner, IRL_SLOW_UNTIL) | YouTube tests the channel again after the burst of 12-21 | median views_3d of the Shorts since 2027-01-01 (before: 4; normal: ~1100) | pending, verdict on 2027-01-15 |
| 2026-12-31 | Old PeakMoments channel tried again, 3 uploads a day (owner, cli.OLD_IRL_*) | a channel left at rest for 14 days gets views again | its Shorts over 600 views at 3 days (before: median 4) | pending, verdict on 2027-01-15 |
| 2027-01-01 | Fix (twitch.seek_input): past 26.5 h of a live, FFmpeg reads a short playlist around the moment (Twitch's clock restarts at 0 there: it read the whole rest of the live) | no more 30 min render timeouts nor empty Shorts on 48 h streams; ~15 h of worker time a day given back | "FFmpeg interrompu", "video vide" and "partial" in the log, VODs rendered per 24 h | pending |
| 2026-12-30 | Fix (trimming._settled_start) : un debut remonte jusqu'a 3 phrases tant que la phrase d'avant commence aussi par un mot de liaison (avant : une seule) | moins de debuts sur "And ..." (irl 12-25, 12-28, 12-29) | coherence du rapport | pending |
| 2026-12-29 | Fix (shorts_upload._made_in_another_part) : un moment fait depuis deux parties d'un meme live est rendu et publie une seule fois | plus de Shorts en double (32 paires en ligne), rendus economises | paires de Shorts de parties differentes se recouvrant a plus de 30 % | pending |
| 2026-12-29 | Fix (trimming.LINKING_WORDS + "Yeah") : un debut sur "Yeah, ..." remonte d'une phrase | moins de debuts sur une reponse (irl 12-11, 12-23, 12-26, 12-28) | coherence du rapport | pending |
| 2026-12-18 | MAX_QUEUED_JOBS 30 -> 40 (palier 3 de remontee Gemini) | plus de VOD gardees en file (60 jetees file pleine le 12-17), cles 3/4 utilisees (7/6 requetes) | VOD rendues/24h, requetes par cle, heure de saturation (reculer si avant le soir), renvois quota | pending |
| 2026-12-17 | VOD_WORKERS 3 -> 4 (palier 2 de remontee Gemini) | plus de VOD rendues/24h, cles 3/4 mieux utilisees (le 12-16 : 23 VOD, ~156 requetes, cles 3/4 ouvertes a 23 h UTC) | VOD rendues/24h, requetes par cle, heure de saturation, file, charge du PC | **ok** (2026-12-18 : 27 VOD/24h, 0 renvoi) - garde |
| 2026-12-23 | Fix (__main__.py) : un plantage Python sort en code 3, que start_monitor.cmd redemarre (avant : code 1, arret definitif) | l'app repart seule apres un MemoryError | "App arretee (code 3)" dans monitor.log | pending |
| 2026-12-22 | A/B gaming_short_no_intro_v1 : sans cold open et 15-30 s (cold_open false, ideal_seconds, trim_rules) | plus de Shorts > 2000 vues (24 % sans cold open contre 9 %) | part > 2000 vues et views_3d of B vs A (PAS la retention : un Short plus court est mecaniquement plus regarde) | pending |
| 2026-12-15 | A/B gaming_no_text_screen_v1 : pas de lecture/commentaire de texte a l'ecran (patch notes, annonce, post, chat) (selection_rules) | perf/retention meilleures (concurrents : ecrans de texte 0.11-0.54x) | retention_pct, perf of B vs A | **not better** (2026-12-22, A 26 / B 31 : vues 974 vs 1044, retention 49 vs 56), removed |
| 2026-12-21 | A/B irl_no_chat_v2 (relance de v1, en pause depuis le 12-15) : moments reperes par le chat seul non rendus (b: skip_chat) | perf meilleure (appris source=chat -0.5) | retention_pct, perf of B vs A | **en pause** (2026-12-29, mediane a 3 j de 4 vues ; reprendre au-dessus de 100) |
| 2026-12-13 | TOP_STREAMER_CLIP_BUDGET 25 -> 30 (palier 1 de remontee Gemini) | plus de candidats par VOD de streamer top ; Gemini tres sous la cible (cle 1 ~64 requetes, k2 3, k3 1 le 12-12) | VOD rendues/24h, requetes par cle, heure de saturation, file | pending |
| 2026-12-21 | A/B irl_no_emotion_v2 (relance de v1, en pause depuis le 12-15) : moments reperes par l'emotion vocale seule non rendus (b: skip_emotion) | perf/retention meilleures (appris emotion=crying -0.6) | retention_pct, perf of B vs A | **en pause** (2026-12-29, mediane a 3 j de 4 vues ; reprendre au-dessus de 100) |
| 2026-12-11 | LiveActions! after the owner's analysis request (own published Shorts 11-02/12-03, GTA left out, views at 3 days): ideal 25-45 s instead of 45-90 (25-30 s median 3354 and 81% retention, 60 s+ median 641 and 41%), the 25 s floor removed and gaming_full_scene_v1 (55-90 s) stopped; chat-spotted moments +10 in the reserve ranking (4 of the 5 biggest hits); voice-emotion moments no longer rendered (median 628, no hit); hooks always statements (question hooks: 8, no hit). Do not lengthen game Shorts again on competitors' numbers: they are single-streamer channels with loyal audiences | more LiveActions! hits (views_3d mean, Shorts over 3000) | views_3d median and mean, retention, length of published Shorts, chat share | pending |
| 2026-12-11 | MAX_QUEUED_JOBS 40 -> 30 (recul) : cles Gemini toutes saturees de plus en plus tot (12-08 23:23, 12-09 20:34, 12-10 12:43 heure locale), VOD renvoyees au lendemain | quota reparti sur la journee, file en attente Gemini qui ne grossit plus | heure de saturation, VOD rendues/24h, renvois quota | pending |
| 2026-12-11 | Fix (trimming.LINKING_WORDS + "Also") : un debut sur "Also, ..." remonte d'une phrase | moins de debuts en plein sujet (irl 12-11) | coherence du rapport | pending |
| 2026-12-09 | A/B gaming_full_scene_v1 : la scene va jusqu'a son vrai resultat, 55-90 s (ideal_seconds + trim_rules) | retention/perf meilleures (nos Shorts 43 s, concurrents 72-76 s ; gaming_length_v1 avait gagne) | retention_pct, perf of B vs A | pending |
| 2026-12-04 | Fix (trimming.LINKING_WORDS + "Well") : un debut sur une replique "Well, ..." remonte d'une phrase | moins de debuts en plein echange (irl 12-03) | coherence du rapport | pending |
| 2026-12-03 | Fix (twitch._download_section) : repli FFmpeg sur le flux HLS resolu par yt-dlp (2 h en 20 s) quand TwitchDownloaderCLI echoue ("Invalid VOD" sur toutes les VOD depuis le 12-02 14:42) | les parties de live se telechargent de nouveau, ~20 VOD/24h | "Echec du telechargement de la partie" dans le log, VOD rendues/24h | pending |
| 2026-12-02 | Fix (trimming prompt) : une lecture a voix haute (article, post) commence au debut du passage lu et finit apres sa fin et la reaction | moins de Shorts IRL qui commencent/finissent au milieu d'un article lu (3 le 12-02, 1 le 12-01) | coherence du rapport | pending |
| 2026-12-01 | Game Shorts under 25 s never rendered (VODAutomationPipeline.gaming_min_seconds = GAMING_MIN_SECONDS, owner's OK): 9 published, 25 discarded on 11-29/30 | Gemini and render time go to longer moments; more LiveActions! Shorts published per VOD | LiveActions! published/discarded per VOD, length of published Shorts | pending |
| 2026-11-30 | Fix (trimming._past_question) : une fin sur une consigne de quiz sans "?" ("Name an ...", "Guess ...") recule ou va jusqu'a la reponse comme une question | plus de fins sur la question suivante d'un quiz (gaming 11-29) | coherence du rapport | pending |
| 2026-11-28 | A/B gaming_visible_event_v1 : evenement visible en jeu avec resultat a l'ecran, pas de discussion (selection_rules) | retention/perf meilleures (concurrents : evenement vu 3.8-6.9x, discussion/reaction 0.18-0.51x) | retention_pct, perf of B vs A | **not better** (2026-12-09, perf 0.3 = 0.3, retention 55.0 vs 54.3), removed |
| 2026-11-28 | A/B irl_on_camera_v1 : ce qui compte se passe a l'image, pas de lecture de posts/actu/chat (selection_rules) | retention/perf meilleures (concurrents : lectures 0.07-0.18x ; appris source=chat -0.7) | retention_pct, perf of B vs A | **B wins** (2026-12-09, perf -0.3 vs -0.4, retention 61.6 vs 49.3) - now default (experiments.py DEFAULTS), removed |
| 2026-11-28 | MAX_QUEUED_JOBS 50 -> 40 (recul du palier 3) : les cles Gemini toutes saturees a 15:29 UTC le 11-27 (avant le soir), 46 VOD renvoyees | quota reparti sur la journee, file qui ne grossit pas | heure de saturation des cles, VOD rendues/24h, renvois quota | **ok** (2026-11-29 : saturation ~20:10 UTC au lieu de 15:29, 20 VOD/24h, ~223 requetes, flash-lite encore ouvert) - garde |
| 2026-11-24 | Fix (vod_acquisition.acquire_due) : un worker ne reprend plus, depuis sa liste perimee, une VOD qu'un autre vient de remettre en attente (Gemini) ou en nouvel essai | plus de VOD relancees toutes les 20 s pendant une pause Gemini (3 tours/minute le 11-24), essais d'une VOD en erreur plus brules d'un coup | "VODs sent back to wait for Gemini" du rapport, "abandonnee apres" dans le log | pending |
| 2026-11-23 | Fix (vod_acquisition._fit_window) : une partie de live qui commence apres la fin de la VOD (coupures du stream absentes de la VOD) prend ses 2 dernieres heures ; Fix (twitch._download_section) : cache TwitchDownloaderCLI par appel, supprime, erreur lisible | plus de parties en echec en boucle (5 streams le 11-22) | "Echec du telechargement de la partie" dans le log, VOD rendues/24h, Shorts en double entre parties | pending |
| 2026-11-22 | Fix (trimming prompt) : un Short qui commence sur une reponse remonte a la question posee/lue, sinon complete=false | moins de debuts sans contexte (2/8 le 11-22) | coherence du rapport | pending |
| 2026-11-21 | Fix (vod_acquisition.record_automation) : une partie de live traitee quitte la file (avant : restait reservee, bloquait le prechargement) ; Fix : errors="replace" sur les sous-processus texte | plus de workers inactifs, plus de VOD rendues | VOD rendues/24h, taille de la file | pending |
| 2026-11-20 | Fix (trimming._settled_start) : un debut sur un mot de liaison (And, But, So...) remonte d'une phrase ; Fix (competitors.NOT_CLIP_CHANNELS) : Rupert Spira hors concurrents | moins de debuts en plein sujet ; donnees concurrents gaming propres | coherence du rapport | pending |
| 2026-11-17 | MAX_QUEUED_JOBS 40 -> 50 (palier 3 de la montee Gemini) | moins de VOD jetees file pleine (38/24h), plus de candidats | VOD rendues/24h, jobs jetes, requetes par cle, file | pending |
| 2026-11-17 | Fix (trimming._past_question) : une fin sur une question sans reponse recule a la phrase d'avant | plus de fins "What do we think about mid boss?" | coherence du rapport | pending |
| 2026-11-17 | A/B irl_short_v1 : Shorts IRL 15-25 s (ideal_seconds + trim_rules) | perf/retention meilleures (appris <25s +0.6, >40s -0.7) | retention_pct, perf of B vs A | **not better** (2026-11-28, perf -0.3 = -0.3, retention A 70.9 vs B 65.6), removed |
| 2026-11-16 | VOD_WORKERS 2 -> 3 (palier 2 de la montee Gemini) | plus de VOD rendues/24h (12, objectif 20), cles 2/3 mieux utilisees (136 requetes/~360) | VOD rendues/24h, requetes par cle, file, charge du PC | pending |
| 2026-11-16 | Fix (trimming._settled_start + prompt) : un debut sur une phrase en minuscule (suite de la precedente) remonte d'une phrase | moins de debuts en plein sujet ("when the deal is done...", 1/4 a 2/4 par jour depuis le 11-13) | coherence du rapport | pending |
| 2026-11-16 | A/B gaming_tight_start_v1 : sujet pose dans les 3 premieres secondes (trim_rules) | retention meilleure (hits concurrents = enjeu <3 s) | retention_pct, perf of B vs A | **B wins** (2026-11-24, perf 0.3 vs -0.1, retention 44.2 vs 40.1) - now default (experiments.py DEFAULTS), removed |
| 2026-11-15 | TOP_STREAMER_CLIP_BUDGET 20 -> 25 (palier 1 de la montee Gemini) | plus de candidats par VOD de streamer top, cles 2/3 mieux utilisees | VOD rendues/24h, requetes Gemini par cle, heure de saturation, taille de la file | pending |
| 2026-11-15 | Fix (trimming._settled_end + highlights.split_sentences) : une fin qui traine ("... Oh She", "... J of K And...") s'arrete au dernier segment Whisper complet de la phrase | plus de fins en pleine phrase (2/4 irl le 11-14) | coherence du rapport | pending |
| 2026-11-14 | Fix (trimming._settled_end) : une fin sur un fragment d'un seul mot sans ponctuation (debut de la scene suivante) s'arrete a la phrase d'avant | plus de fins "There's no quest. Oh" (gaming 11-14), "Okay. Tell" (11-08) | coherence du rapport | pending |
| 2026-11-24 | After a YouTube warning on a CaseOh GTA 6 Short (~12 swear words, GTA's subtitles swearing on screen), owner's rules: a moment with more than 5 swear words is dropped; muting stays on the word only (0.15 s); swear words written in the picture (game subtitles, chat overlay) are blurred while they show (onscreen.py, RapidOCR on every rendered Short, ~1 s per second of Short) | no more warnings for language | YouTube problems on new Shorts, render time per Short | pending |
| 2026-11-20 | GPU transcription with faster-whisper's batched pipeline (batch 16), its ~30 s segments cut into sentences (transcription._sentences); measured 3.4x faster on 20 min of a real stream, with punctuation and fewer misheard words (owner's OK). Plus, during the GTA 6 week, one worker and 10 queue places kept for the other streams | the transcription bottleneck (623 min + 315 min GPU wait per 24 h) shrinks; PeakMoments fed again | durees transcription per VOD, VODs rendered per 24 h, Short coherence (starts/ends) | pending |
| 2026-11-19 | Live clipping ON (LIVE_CLIPPING=1 in .env, owner's OK): a stream is processed in 2-hour parts while live ("<vod id>p<n>", TwitchDownloaderCLI audio range), its last part once it ends; a stream under 2 h or first seen ended is a whole VOD as before. Owner: remove it if it overloads the Gemini quota | Shorts published while the live is still on (fresher) | hours between a moment and its publication, Gemini requests per day vs before, duplicate Shorts across parts, VODs rendered per 24 h | pending |
| 2026-11-18 | App-wide Gemini pause of 10 min (OVERLOAD_PAUSE, owner's OK) once a call found every model overloaded; plus quota counts no longer lost between workers (daily_quota lock). Before: each VOD retried the 5 models on its own, up to ~170 requests burnt in the 15-17 h UTC overload of 11-17, keys 1-2 closed early | fewer requests burnt on 503, keys last longer, more VODs per day | VODs sent back for Gemini, requests per key and hour each key closes, VODs rendered per 24 h | pending |
| 2026-11-17 | Hook rule (owner's idea): when the clip itself raises a question, the hook may ask it explicitly ("Can he really pull this off?"); hook only, never a selection or score criterion | more viewers watch to the end | retention_pct and views_3d of Shorts whose hook ends with "?" vs the others, per channel | pending |
| 2026-11-17 | Bandwidth measured again every hour (cli BANDWIDTH_CHECK_SECONDS, owner's OK), between two downloads; before, one bad start-up measure (1000-1596 Ko/s instead of ~12000) capped the downloads until the next restart | no day lost to a bad measure; fairer measure of VOD_WORKERS 3 | "Telechargements des VOD limites" log lines, VODs rendered per 24 h | pending |
| 2026-11-14 | Reserve pre-gate moved before the download (vod_acquisition.worth_downloading, owner's OK): a VOD with no chance to enter its channel's reserve is no longer downloaded (~1 downloaded VOD in 3 was dropped right after) | bandwidth goes to useful VODs, more VODs rendered per 24 h | VODs rendered per 24 h, "non telechargee" log lines, keys 2/3 usage | pending |
| 2026-11-13 | MAX_OVERLOADED_TRIES 2 -> 5 (owner's OK): on 503 every model of the lane is tried before the VOD waits 30 min; 3 keys make quota no longer scarce | fewer VODs sent back to wait for Gemini, more VODs rendered per 24 h | VODs sent back (report's gemini line), VODs rendered per 24 h, keys 2/3 usage | pending |
| 2026-10-23 | Gemini picks each Short's start and end (trimming.py); 30 s length test dropped | Shorts understandable alone, complete endings | share watched (retention_pct), views_3d | pending |
| 2026-10-23 | Cold open 3 s, starting 1 s before the reaction | fewer swipe-aways in the first seconds | retention_pct of cold_open=yes vs no | pending (early data: -0.3 pts for cold_open=yes) |
| 2026-10-23 | Ranking learned from real results (performance.py) | better Shorts published first | correlation of predicted_points with results (reliability) | pending (needs 30 measured Shorts) |
| 2026-10-23 | Gemini score reweighted by how well it predicts results | | gemini_weight | 0.89 on gaming (2026-10-23) |
| 2026-10-23 | Competitor format guide (competitors.py, weekly) used in selection, bounds, hooks, titles | Shorts made like the ones that work elsewhere | retention_pct and views of Shorts made after it vs before | pending |
| 2026-10-22 | Sharper encoding (CRF 18, Lanczos, sharpening), Twitch source quality | better-looking Shorts | retention_pct | pending |
| 2026-10-23 | A/B gaming_title_style_v1: shorter, less emoji titles | retention/views closer to competitor hits | retention_pct, views_3d of B vs A | **not better** (2026-11-01, B retention 66.5 vs A 64.4), removed |
| 2026-10-23 | A/B irl_title_style_v1: shorter, less emoji titles | retention/views closer to competitor hits | retention_pct, views_3d of B vs A | **not better** (2026-11-03, A retention 64.2 vs B 43.9), removed |
| 2026-10-24 | A/B gaming_length_v1: longer Shorts (45-90s vs guide's 15-45s) | retention/views closer to competitor hits (median 74s) | retention_pct, views_3d of B vs A | **B wins** (2026-11-01, retention 69.3 vs 61.7) - now default (experiments.py DEFAULTS), removed |
| 2026-10-26 | A/B irl_length_v1: longer Shorts (30-50s vs guide's 15-25s) | retention/views closer to competitor hits (top third 45s) | retention_pct, views_3d of B vs A | **not better** (2026-11-03, A retention 53.0 vs B 53.7, perf A 0.3 vs B 0.0), removed |
| 2026-11-03 | A/B irl_dialogue_v1: favorise dialogue/invite avec chute claire, evite le solo silencieux (ohnepixel) | retention/views plus proches des hits | retention_pct, views_3d of B vs A | **not better** (2026-11-17, perf -0.4 = -0.4, retention B 47.7 vs A 63.0), removed |
| 2026-11-03 | Fix (highlights.py): une phrase sans ponctuation finale (hesitation, silence qui traine) peut maintenant se continuer au-dela d'une pause de 1.5s (jusqu'a 4s) au lieu de se couper en phrase separee | moins de Shorts coupes en plein mot/pensee (irl, 2 des 3 derniers controle qualite) | coherence du rapport (debut/fin), controle qualite | pending |
| 2026-10-26 | Fix: a failed Gemini trim call (quota/network) still snaps every moment's end to a sentence boundary, instead of keeping the raw un-snapped end | fewer mid-word/mid-sentence cuts | Gemini quality-check defects on our Shorts | pending |
| 2026-10-26 | Fix: a partial trim (end only, no start) no longer crashes the whole VOD (missing "start" key) | fewer VOD retries/losses | "erreur inattendue" / KeyError in the log | pending |
| 2026-10-30 | Fix: when Gemini's trim answer for a moment is rejected or missing, its start is now also recalee on a sentence boundary (only the end was before) | fewer "no context at start" / early cuts | Gemini quality-check defects on our Shorts | pending |
| 2026-11-06 | A/B gaming_interaction_v1: favorise interactions entre personnes avec chute, evite action seule/compilations | retention/views plus proches des hits | retention_pct, views_3d of B vs A | **not better** (2026-11-16, perf A 0.6 vs B 0.3, retention 53.5 vs 53.9), removed |
| 2026-11-06 | Fix (highlights.py): un segment en minuscule rejoint la phrase precedente jusqu'a 6 s de pause | plus de Shorts qui commencent/finissent sur un bout de phrase ("not.", "I walked in and") | coherence du rapport | pending |
| 2026-11-08 | A/B irl_cold_open_v1: pas de cold open sur PeakMoments (b: cold_open false) | retention meilleure si le cold open nuit en IRL (points appris -0.4) | retention_pct, perf of B vs A | **not better** (2026-11-19, retention B 69.2 vs 57.8 mais perf -0.4 vs -0.3, vues 5 vs 9), removed |
| 2026-11-07 | Fix (vod_shorts._clip_bounds): les marges avant/apres restent dans le silence, plus de mots de la phrase suivante/precedente | fin propre au lieu de "... Okay. Tell" | coherence du rapport | pending |
| 2026-11-13 | Fix (trimming._past_question) : une fin sur une question va jusqu'a la phrase-reponse (< 2 s apres, dans la limite) | plus de fins "can they break?" (2/8 le 11-13 malgre le prompt) | coherence du rapport | pending |
| 2026-11-12 | Fix (vod_pipeline._trimmed) : un moment encore plus long que la limite apres le trim (trim Gemini refuse/injoignable) n'est plus rendu | plus de Shorts de 126-180 s (2 publies/rendus irl le 11-11, VOD 2925140576) | duree des Shorts dans la coherence du rapport | pending |
| 2026-11-11 | Fix (shorts_upload._ready_shorts) : un moment rendu deux fois (VOD reprise apres Gemini indisponible) n'est publie qu'une fois, seul son rendu le plus recent est garde | plus de doublons publies (3 depuis le 11-09) | doublons par (candidate_id, candidate_start) dans les manifestes | pending |
| 2026-11-11 | Fix (trimming.py) : le prompt interdit de finir sur une question sans reponse ou le debut d'une nouvelle scene | moins de fins "What is that?" (3/4 gaming, 2/4 irl le 11-11) | coherence du rapport | pending |
| 2026-11-10 | Fix (transcription.py): Whisper GPU dans un sous-processus, repli CPU si crash cuDNN | l'app ne s'arrete plus en silence (3 crashs 11-07/11-09) | throughput, "Application Error" python.exe dans le journal Windows | pending |
| 2026-11-08 | DOWNLOAD_SHARE 0.10 -> 0.25 (cli.py) | telechargements plus rapides (VOD de 48 h bloquant la file) | throughput du rapport | pending |
| 2026-11-02 | Trimming reecrit (hors boucle): debut/fin cales sur un sujet complet, Shorts gardent leurs mots parles | moins de debuts/fins incomplets | coherence du rapport (debut/fin), controle qualite Gemini | pending (aucune donnee encore) |

## Entries

### 2027-01-02 - controle de la reserve avant le trim (Gemini economise)

- App (les 2 chaines) : le correctif des 26 h 30 tient : les 3 parties bloquees sont finies en 1 a 7 min de rendu, 0 "FFmpeg interrompu" depuis. 55 VOD analysees, 23 avec des Shorts rendus
  (18 la veille), malgre ~11 h sans app (arret de Windows vers 05 h, retour a 15:42). Les 4 cles fermees vers 22 h locale, 13 VOD en attente de Gemini : pas de palier. 27 VOD sans aucun moment
  admis passaient quand meme par le trim : arretees avant maintenant (test ajoute, app relancee). Gain a mesurer demain.
- Gaming : coherence 4/4. 10 publies/24 h. gaming_short_no_intro_v1, vues a 3 j : A 834 (20 mesures, 1 > 2000), B 1010 (26, 2 > 2000, dont un a 13207) : attente de 40.
- IRL : coherence 3/4 (appel Claire Valdez coupe juste apres la reponse). 1 publie/24 h (limite respectee). Un Short du 12-31 (Lacy) a 561 vues a 1 j, les autres 0 a 2. Ancienne chaine :
  3 publies/24 h, 6 en tout, 3 mesures, 0 au-dessus de 600 (0 a 1 vue). Tests v2 toujours en pause.
- Instagram 10/10, Facebook 10/10, TikTok 4 (limite du jour), 0 copyright dans le log. Guide concurrents le 2027-01-06.

### 2027-01-01 - Shorts au-dela de 26 h 30 de live (corrige) ; audio coupe retelecharge

- App (les 2 chaines) : l'horloge video de Twitch repart a 0 apres 26 h 30. FFmpeg ne trouvait plus le moment et lisait la suite du live : 30 min par rendu, puis
  echec ou video vide de 261 octets, prise ensuite pour un Short pret. 3 parties (stableronaldo p12 et p13, Quin69 p11) refaites 9 fois le 12-31 : ~15 h de travail
  perdues. Corrige (twitch.seek_input) : rendu reel a 45 h en 21 s, son cale a 0,05 s. 2 videos vides supprimees de la reserve, aucune trouvee en ligne. Une video sans
  image est maintenant une erreur. Audio d'une partie coupe par un arret (NICKMERCS p2, 7 essais en echec) : retelecharge.
- Gaming : coherence 4/4. 13 publies/24 h. gaming_short_no_intro_v1 : vues a 3 j A 961 (13 mesures, 0 > 2000), B 1025 (17, 1 > 2000) : attente de 40. Production 7 j :
  chat 57 pub/25 res/42 jetes (34 % jetes), transcript 18/3/47 (69 %), 6e releve de suite. Concurrents : 7 Shorts nouveaux, rien de net.
- IRL : coherence 2/4 (debuts "But yeah, we're gonna do", deja a 55 s donc sans recul possible, et "He's an avowed Maoist") ; pas de cause commune, a revoir demain. 4 publies/24 h,
  tous avant le passage a 1 par jour (12-31 16:52), 0 depuis. Ancienne chaine : 3 publies, 0 mesure. Tests v2 toujours en pause. Just Chatting 20/13/47 (59 % jetes).
- Debit : 18 VOD/24 h, file 40, 162 jobs jetes ; les 4 cles fermees a 23:45 (flash-lite reste) : cible atteinte, pas de palier. Mesurer demain l'effet du correctif.
  Instagram 10/13 (3 ProcessingFailedError, 23 %), Facebook 13/13, TikTok 4 (limite du jour). 0 copyright dans le log. Guide concurrents le 2027-01-06.

### 2026-12-31 - aucun changement ; app arretee depuis le 12-30 a 19:04

- APP ARRETEE : derniere ligne du log le 12-30 a 19:04:11, plus aucun processus a 00:15, PC allume et sans veille. Ni trace d'erreur, ni plantage Windows a
  cette heure : fenetre fermee ou processus tue, sans doute a la main (non prouve). Non relancee par la routine (arret peut-etre voulu, aucun code change) ; signale au proprietaire.
- Gaming : coherence 4/4. 7 publies/24 h. gaming_short_no_intro_v1 : vues a 3 j A 820 (6 mesures), B 1025 (13), aucun > 2000 ; un Short B du 12-28 a deja 11015 vues
  (Jynxzi dame, 17 s) : attente de 40. Production 7 j : chat 56 pub/24 res/45 jetes (36 % jetes) vs transcript 20/4/70 (74 %), 5e releve de suite.
- IRL : coherence 3/4 (1 debut sur une reponse, "Oh, yeah, I thought..."). Debuts "Oh/Okay" + mot de liaison : 10 Shorts sur 796 depuis le 12-10 (1 %), pas tous fautifs :
  pas de fix. 1 publie/24 h. Vues toujours effondrees (0 a 26 a 1 j du 12-27 au 12-29) : tests v2 toujours en pause. Just Chatting 17/11/54 (66 % jetes).
- Debit : app active ~9 h sur 24 (veille de 01:38 a 11:57, puis arret), 15 VOD, 59 jobs jetes : jour non mesurable, pas de palier. Instagram 6/7 (1 ProcessingFailedError),
  Facebook 7/7, TikTok 4 (limite du jour), 0 copyright dans le log. Bloque en traitement, a supprimer dans Studio : SggAzDOFzJs. Concurrents : pas de donnees nouvelles, guide le 2027-01-06.
- Cleanup (owner request): cleanup_finished_vods only knew plain VOD ids, so the files of live parts ("<vod>p<n>") were never deleted
  (11 GB, back to 41 days). It now handles parts, keeps only the Shorts still publishable (listed, not published, under 14 days), keeps
  every manifest 30 days (duplicate guard, statistics), and leaves a VOD alone for 6 h after its last file change. One-off purge done:
  data/ 12.8 GB -> 1.8 GB, reserve untouched (39 Shorts).

- Peak Live Moments views (owner's question): collapse dated to 12-21. Ten HasanAbi Shorts went out in 14 h (12-21 20:58 to 12-22
  11:02, 1440p bug) on a 4-day-old channel: likely cause, not proven (one Short at 14:35, before any change, already had 2 views).
  1440p itself is unlikely: LiveActions! uses it too and recovered on 12-22/23. Owner's OK: 1 upload a day for 14 days.

### 2026-12-30 - debuts sur "And ..." (corrige) ; guide concurrents refait

- Subtitles (owner report on Short IosaGtbFbEE, "i'm" alone on screen too long): two causes. A group could run over a silence, so its first word stayed until the next one; Whisper also stretches some words over silences (up to 13 s). Groups now stop at a pause over 0.6 s; a word over 1 s is cut to 0.6 s, at its end when the next word follows at once, else at its start. On up to 120 random 40 s windows: subtitles shown over 1.5 s went from 180 (longest 29.1 s) to 14 (longest 1.6 s).
- Gaming : coherence 4/4. 13 publies/24 h (5 Valkyrae de suite, 58 a 760 vues a moins d'un jour). Test short_no_intro : vues a 3 j A 820 (6 mesures), B 1025 (13),
  aucun > 2000 des deux cotes : attente de 40. 4 Shorts bloques en traitement a supprimer dans Studio : rQwhJ_XXs-s, Gfa86U_6APY, m_UmSIENt4U, w3s30ls1opg.
- IRL : coherence 3/4 (debut sur "And I was like" : le recul s'arretait apres une phrase, elle-meme liee ; 3 cas du 12-25 au 12-29, corrige). 4 publies/24 h.
  Vues toujours effondrees (mediane a 3 j de 1 a 19 selon le jour depuis le 12-21) : tests v2 toujours en pause.
- Debit : 23 VOD/24 h, file 20, 22 jobs jetes ; les 4 cles fermees a 22:34 UTC (seul flash-lite reste) : cible atteinte, pas de palier. Instagram 13, Facebook 13, 0 echec ;
  TikTok par Buffer marche (3 publies le 12-29) ; 0 copyright dans le log. Prochain guide le 2027-01-06.

### 2026-12-29 - moments publies deux fois (corrige) ; tests IRL en pause

- Gaming : 32 paires de Shorts en ligne montrent le meme moment (2 chaines, depuis le 11-23), dont 2 le 12-28 (Jynxzi dame, Sodapoppin or). Cause : apres une
  veille du PC, une partie de live est recalee sur la VOD entiere (_fit_window) et refait les moments des autres parties. Corrige (shorts_upload) :
  jamais rendu ni publie deux fois ; verifie au redemarrage (2 doublons retires de la reserve). Test short_no_intro : A 7, B 13 (vues 614 vs 1025) : attente de 40.
- IRL : vues a 3 j effondrees, mediane 1179 (19 Shorts du 12-17 au 12-20) puis 4 (19 depuis le 12-21, jour de la rafale) ; cause non prouvee. Mediane < 100 :
  tests v2 en pause (regle du 12-15). Coherence 2/4 (VOD de Maya) ; 4e debut sur "Yeah" depuis le 12-11 : ajoute aux mots de liaison. 4 publies/24 h, 2 de suite max.
- Debit : PC allume ~9 h (00 h-01 h, 16 h 27 et apres), 27 VOD rendues, file 3, cles 1/2/3 fermees a 17:45/20:15/23:43, cle 4 ouverte, 9 attentes Gemini (503) : pas de
  palier. Instagram 12/12, Facebook 12/12, 0 copyright, 0 bloque. TikTok 0/12 : BUFFER_API_KEY absente de .env. Le rapport lit aussi monitor.old.log. Guide le 12-30.

### 2026-12-28 (proprietaire) - TikTok par Buffer

- TikTok a refuse l'acces direct de l'app le 2026-12-17 (usage personnel non accepte). Les Shorts gaming
  passeront par l'API de Buffer (buffer_app.py), 4 par jour maximum, des que BUFFER_API_KEY est dans .env ;
  sans la cle, TikTok est ignore. L'ancienne erreur "unaudited_client..." ne doit plus apparaitre ensuite.

### 2026-12-28 - aucun changement ; PC allume ~2 h 30 sur 24 h

- Gaming : coherence 3/4 (la fin sur "What is that?" est le meme Short que les 12-26 et 12-27). 5 publies/24 h. gaming_short_no_intro_v1 :
  A 3, B 10 mesures (vues 780 vs 1013) : attente (40 par variante). Concurrents, 9 Shorts des 12-24/25 : pas de signal net.
  Production 7 j : chat 69 pub/16 res/29 jetes (25 % jetes) vs transcript 26/3/63 (68 %) ; Rainbow Six 27/0/4.
- IRL : coherence 3/4 (1 debut confus, "Why the fuck? What? Chat BBT"). 4 publies/24 h (limite respectee), HasanAbi 2 de suite max.
  Tests v2 : no_emotion A 9 / B 6, no_chat A 13 / B 2 : attente. Concurrents, 18 Shorts vus des 12-24/25 : haut = Kai Cenat et sa
  Lambo (10.5x, 30 s), bas = discussions assises de Hasan (0.2-0.3x, 66-73 s) : confirme. Just Chatting 24/10/63 (65 % jetes).
- Debit : PC en veille de 00:21 a ~22:08, 5 VOD rendues/24 h, 67 jobs jetes file pleine : jour non mesurable, pas de palier Gemini.
  Depuis le reveil : Instagram 5/5, Facebook 5/5, 0 "BLOQUES EN TRAITEMENT", 0 copyright dans le log. Guide concurrents le 12-30.

### 2026-12-27 (proprietaire) - garde-fou contre les envois en trop, envois coupes detectes

- Avant chaque envoi, l'app lit les Shorts reellement en ligne sur la chaine (1 unite d'API) : ceux qu'elle ne
  connait pas comptent dans la limite des 24 h. Lecture impossible = rien n'est envoye. Plafond absolu de 15 par
  24 h sur LiveActions! (sonde d'un envoi par heure comprise), 4 sur Peak Live Moments.
- Cause des 5 Shorts bloques du 12-24 : une coupure pendant l'envoi laisse une video vide (duree P0D), que l'essai
  suivant prenait pour le Short publie. Corrige (youtube.find_uploaded_video) : le Short est renvoye.
- Statistiques (toutes les 6 h) : "BLOQUES EN TRAITEMENT depuis plus de 24 h, a supprimer : ..." dans le log. A
  chaque routine, chercher cette ligne et la signaler au proprietaire (suppression a la main dans Studio).
- Le proprietaire a refuse la publication reservee a 12h-18h : ne pas la reproposer.

### 2026-12-27 (proprietaire) - avertissement verifie, 5 Shorts bloques supprimes

- Page des avertissements de LiveActions! : 1 sur 3, recu le 2026-10-18, demande faite par Caedrel lui-meme
  (4 videos), expire dans 20 jours (~2027-01-16) si la formation "Ecole du droit d'auteur" est suivie. Peak Live
  Moments : aucun avertissement.
- 5 Shorts de Jynxzi du 12-24 (coupures reseau) restes "processing" 3 jours, duree nulle, 0 vue : supprimes a la
  demande du proprietaire et retires de published_shorts.json. Pas des retraits de YouTube.

### 2026-12-27 - aucun changement ; app repartie depuis 1 h seulement

- Gaming : memes Shorts rendus que le 12-26 (coherence 3/4, 1 fin sur "What is that?"). 6 publies/24 h. gaming_short_no_intro_v1 :
  A 4, B 13 mesures (vues 612 vs 968) : attente (40 par variante). Production : controle d'image figee, voir Knowledge.
- IRL : memes Shorts rendus que le 12-26. 0 publie/24 h : 12 en reserve, fenetre ouverte de 23:39 a 00:39, a verifier au
  prochain run. Tests v2 : no_emotion A 9 / B 6, no_chat A 13 / B 2 : attente. Concurrents : pas de donnees nouvelles, guide le 12-30.
- Debit : 0 VOD rendue/24 h (PC en veille jusqu'au 12-26 a 23:01), file 35 : jour non mesurable, pas de palier. Reseau revenu
  (0 % de pings perdus). Depuis le reveil : Instagram 5/6, Facebook 5/6 (1 coupure DNS chacun), 0 copyright dans le log.
  Les "HTTP 403" de yt-dlp ne font perdre aucun moment (un controle impossible garde le moment).

### earlier (2026-10-23 to 2026-12-26)

- 12-26 : aucun changement ; PC en veille 37 h, 3 ecrans bleus 0x133 le 12-24 (cause non cherchee), Wi-Fi a 36 % au reveil ; 47 VOD terminees de 01 h a 09 h 20 le 12-25.
- 12-25 : coupures reseau du PC (DNS, Wi-Fi) du 12-24 12 h au 12-25 00:52, 4 VOD/24 h ; Asmongold assis qui commente en haut chez les concurrents (3.6-20.7x), a reconfirmer.
- 12-23 (proprietaire) : Instagram en 720p30, 3 essais ; signaler les ProcessingFailedError au-dela de ~10 %.
- 12-23 : MemoryError sans redemarrage corrige (code 3) ; guide hebdo refait ; coiffeuse retiree des concurrents.
- 12-22 (proprietaire) : gaming_short_no_intro_v1 lance. Verdict a 40 Shorts mesures a 3 jours par variante, sur la part > 2000 vues et
  views_3d (pas la retention). Refuses, ne plus proposer : format "Top 5", specialisation (echecs), baisse de xQc / LIRIK.
- 12-22 (proprietaire) : etude concurrence. Cold open LiveActions!, n=415 : sans = 24 % de Shorts > 2000 vues, avec = 9 % (observationnel).
  Premove Clips (un seul theme, echecs, 10-20 s) : mediane 337 k ; "Top 5" : gros pics, tres irregulier.
- 12-22 (proprietaire) : bug 1440p (WinError 32) du 12-21 16:38 au 12-22 11:40, 39 Shorts en trop en ligne, vues faussees par la rafale.
  Peak Live Moments : 2 Shorts de suite max du meme streamer, 3 par streamer dans la reserve. A verifier a chaque routine :
  aucun "[echec upload] ... WinError", 4 envois IRL max par 24 h, 2 de suite max.
- 12-21 (proprietaire) : YouTube envoye en 1440x2560 (copie agrandie, CRF 16), fichier local en 1080p ; Instagram abandonne un envoi non
  traite en ~33 s (1080p60 : 7 echecs sur 10, 720p30 : 1 sur 10), 720p30 depuis le 12-23 ; hashtags par app (Instagram et Facebook
  "#reels #gaming #twitch #viral #fyp", TikTok "#fyp #foryou #gaming #twitch #viral").
- 12-21 : tests IRL relances en v2 sur Peak Live Moments (20 publies, mediane a 3 j ~1140 vues) ; 7 VOD/24h (veille du PC, 503 Google).
- 12-19 (proprietaire) : limite de 4 Shorts IRL par 24 h glissantes respectee (RollingQuota probe=False, 8 publies le 12-18).
- 12-19 : aucun changement ; 11 VOD/24h, 207 VOD ecartees par le filtre de reserve (reserves pleines) : dans ce cas monter Gemini n'apporte rien.
- 12-18 : palier Gemini 3 (MAX_QUEUED_JOBS 30 -> 40) ; palier 2 mesure a 27 VOD/24h, ~140 requetes, 0 renvoi.
- 12-17 (proprietaire) : IRL publie sur Peak Live Moments (UC6a8krAaLh2ZTb6jxCDWB2g), ne pas comparer a l'ancienne chaine.
- 12-17 : palier Gemini 2 (VOD_WORKERS 3 -> 4) ; 23 VOD/24h. Instagram refusait les 1080p60 de plus de ~45 s (voir 12-21 pour l'etat actuel).
- 12-16 (proprietaire) : reserve et rang de rendu IRL proportionnels aux 4 publications/jour (12 en reserve, rang 6) ;
  TikTok public seulement, sans brouillons, app en revue : ne pas la retirer. Guide hebdo refait (gaming 25-45 s).
- 12-15 : gaming_no_text_screen_v1 lance (retire le 12-22) ; app arretee une partie du 12-14/15 (volontaire).
- 12-15 (proprietaire) : IRL bridee depuis le 11-02 (mediane 4 vues) : 4 uploads/jour (IRL_DAILY_UPLOADS), HasanAbi NE PAS limiter, tests IRL en pause jusqu'a une mediane > 100 vues a 3 j ; VOD GTA V a la moitie du budget (GTA_V_NAMES).
- 12-13 : irl_no_chat_v1 lance ; palier Gemini 1 (TOP_STREAMER_CLIP_BUDGET 25 -> 30) ; 20 VOD/24h.
- 12-12 : test irl_no_emotion_v1 lance (emotion seule non rendue) ; aucun test gaming (reglages du 12-11 en mesure) ; 19 VOD/24h apres le recul file 40 -> 30.
- 12-04 a 12-11 : "Well" et "Also" ajoutes aux mots de liaison du debut ; irl_on_camera_v1 adopte (ret 61.6 vs 49.3),
  gaming_visible_event_v1 retire (egal) ; MAX_QUEUED_JOBS 40 -> 30 le 12-11 (cles saturees de plus en plus tot) ;
  12-04 : toutes les cles fermees 15:33-16:43 UTC (503 + rattrapage) ; Google compte ~20/modele quand l'app en compte ~10.

- 12-03 : TwitchDownloaderCLI 1.56.5 echouait sur toute VOD ("Invalid VOD") ; repli FFmpeg sur le flux HLS (yt-dlp), puis CLI mis a jour en 1.56.6 (OK du proprietaire ; ancien exe dans tools/TwitchDownloaderCLI-1.56.5-backup).

- 11-21 (proprietaire) : l'app est parfois fermee expres (fenetre ou PC) ; une periode sans log n'est pas un bug, pas de watchdog ; compter le debit sur les heures ou l'app tournait.
- 11-14 (proprietaire) : JAMAIS de streamer des listes du proprietaire (top_streamers_*.txt, favored_streamers.txt) dans blocked_streamers.txt (l'app le refuse) ; un probleme sur leurs Shorts est seulement note. Les 2 Shorts kaicenat "disparus" = traitement YouTube abandonne (PC eteint), suivi depuis par youtube._wait_for_processing.
12-01/12-02 : coherence correcte sauf lectures d'article irl coupees (fix du prompt de trim) ; journee de 503 Google le 12-02.

- 11-30 : fin sur une consigne de quiz sans "?" corrigee (_past_question) ; 23 VOD/24h, saturation 19:46 UTC.
- 11-29 : recul MAX_QUEUED_JOBS valide (saturation ~20:10 UTC au lieu de 15:29, 20 VOD/24h) ; coherence correcte.
- 11-28 : irl_short_v1 retire (perf egale, retention A 70.9 vs 65.6) ; gaming_visible_event_v1 et irl_on_camera_v1 lances ; MAX_QUEUED_JOBS 50 -> 40 (cles saturees a 15:29 UTC) ; 30 VOD/24h.
- 11-25 : aucun bug, app fermee la nuit (voulu) ; floutage OCR des gros mots : rendu ~20 min pour 11 Shorts.
- 11-18 a 11-26 (proprietaire) : semaine de lancement GTA 6 (launch_event.py, tag before-gta6-launch), terminee et revertie ; ne pas regler sur ses chiffres.
- 11-24 : gaming_tight_start_v1 adopte (B : perf 0.3 vs -0.1, retention 44.2 vs 40.1) ; fix des VOD reprises par un autre worker pendant une pause Gemini ; 6 VOD/24h.
- 11-23 : parties de live au-dela de la fin de la VOD (coupures du stream) corrigees (_fit_window), cache TwitchDownloaderCLI supprime ; 16 VOD/24h.
- 11-22 : debuts sur une reponse sans question corriges (prompt de trim), 19 VOD/24h apres le fix des parties de live.
- 11-21 : parties de live jamais closes (workers a l'arret) corrigees ; errors="replace" sur les sous-processus ; 9 VOD/24h.
- 11-20 : debuts sur "And..." corriges, faux concurrent "Buddha at the Gas Pump" retire, guide refait ; transcription = etape limitante.
- 11-19 : irl_cold_open_v1 retire (cold open garde) ; Google ferme chaque modele a 20 quand nos compteurs lisent 6-16 ; 9 VOD/24h.
- 11-18 : debit 6 VOD/24h (vagues de 503 Gemini 15-17 h UTC), aucun verdict, durees par etape loguees.
- 11-17 : fins sur une question nouvelle corrigees (_past_question), irl_dialogue_v1 perdu, MAX_QUEUED_JOBS 40 -> 50.
- 11-16 : debuts en plein sujet corriges (_settled_start), gaming_interaction_v1 perdu, VOD_WORKERS 2 -> 3.
- 11-14 : fins sur un fragment de la scene suivante ("There's no quest. Oh") corrigees (_settled_end).
- 10-23 baseline : gaming 66 mesures, IRL 0 ; tests titres lances (perdus ensuite). 10-24 test
  gaming_length_v1 (45-90s, gagne le 11-01), 10-26 irl_length_v1 (perdu le 11-03). Bugs de coupe
  corriges (fin non recalee sans Gemini, KeyError 'start', plafond 58s). 10-27/28 (proprietaire) :
  sous-titres mot a mot, 2 VOD en parallele, prefetch, cadrage split, TikTok brouillons IRL,
  rendus limites au top 15, refus Gemini dans gemini_refusals.log. Debit 2-11 VOD/24h, goulot
  quota Gemini (proposition tier payant). 10-29/31 : Gemini sature,
  tests sous le seuil ; 10-30 panne DNS (app relancee) et fin de Short non recalee corrigee (trimming).
  11-01 : gaming_length_v1 gagne (45-90s par defaut), gaming_title_style_v1 retire. 11-02 : quota
  Gemini a sec ; trimming "sujet complet" reecrit par le proprietaire (commit dfdf63e). 11-03 : fix
  split_sentences (phrase inachevee tolere 4 s de pause), irl_title_style_v1 et irl_length_v1 perdus,
  irl_dialogue_v1 lance. 11-04 : Gemini sature, 1 VOD/24h, defauts de coherence sur le chemin de secours.
  11-05 : Gemini sature 7e jour, 2 VOD/24h. 11-06 : vraie cause des coupes en plein mot (split_sentences
  gardait les bouts en minuscule comme phrases a part) corrigee, guide refait, gaming_interaction_v1 lance.
  11-06 (proprietaire) : chaines en "not made for kids", moments avec musique plus rendus (MAX_MUSIC_SHARE).
  11-08 : app arretee ~2 jours, VOD de 48 h bloquant le telechargement, DOWNLOAD_SHARE 0.25 ; fins
  debordant sur la phrase suivante (marge de rendu) corrigees ; irl_cold_open_v1 lance. 11-09 : PC en
  veille toute la nuit (0 VOD), anti-veille accepte par le proprietaire.
  11-09 (proprietaire) : tier Gemini payant NON (ne pas reproposer sans chiffres apres economies) ;
  plusieurs Shorts d'une meme VOD OK, pas de plafond par VOD ni par streamer.
  11-10 : app tuee en silence par un crash cuDNN (transcription GPU) ; transcription GPU mise dans un
  sous-processus avec repli CPU. 2 VOD/24h.
  11-11 : doublons publies (moment re-rendu apres 503) corriges ; regle de trim "pas de fin sur une question".
  11-12 : Shorts IRL de 126-180 s (trim refuse) plus rendus ; les 3 doublons LiveActions! sont geres par le
  proprietaire lui-meme : ne plus les proposer ni les rappeler.
  11-13 : fins sur une question (garde-fou trimming._past_question), guide hebdo refait ; 8 VOD/24h, renvois
  Gemini tous en 503.
  11-15 : fins IRL "... Oh She" corrigees (dernier segment Whisper complet) ; palier Gemini 1
  (TOP_STREAMER_CLIP_BUDGET 20 -> 25).
