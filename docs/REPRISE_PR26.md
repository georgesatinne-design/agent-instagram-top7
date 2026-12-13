# Illyadera · intégration de la PR 26

## Préparation

- Base testée initialement `9ae8e61`, ancienne tête VNext `3def3ce`, réunion des historiques `16776c9`. Les fichiers de simulation et les reçus de test restent hors du dépôt.
- Relever les SHA de la tête et de la base GitHub. Si la base a évolué, réintégrer ses changements sur VNext sans forcer et relancer les contrôles. Vérifier les résultats sur le SHA exact.
- Reproduire sous Python 3.12 dans une copie isolée sans secrets. Installer `requirements.txt`, puis exécuter `python -m compileall -q .` et `python -m unittest discover -s tests -v`. Pour la voix réelle, installer Piper et le modèle Siwis épinglés dans le workflow Reels. Pour le diagnostic des pages publiques, exécuter `python audit_sources_classements.py`. Un site lisible ne confirme aucun rang.
- Les tests hebdomadaires simulent les horaires, le flux principal et la sélection des Stories. Ils ne prouvent ni la disponibilité des services ni la diffusion. Le test de quota simule le refus 429 et son expiration. Le journal de quota est alimenté au prochain refus avec délai numérique dans une exécution de production dotée du journal durable. Aucune valeur historique n’est injectée.
- Contrôler les rapports de validation par catégorie avant toute exploitation. Les dossiers manga sont des reconstitutions. Contrôler le classement final après audit ISBN, le nombre de couvertures, les éventuels genres incertains et les huit pages. Un score interne ne certifie pas l’exhaustivité nationale.

## Déploiement après accord explicite

1. Vérifier que les workflows à mutation ne sont pas en cours. Conserver la valeur initiale de la variable Actions `ILLYADERA_PAUSE_PUBLICATION`, la passer à `1` et vérifier la pause avant intégration. Consigner le SHA de main et les derniers reçus. Ne pas lancer manuellement les workflows de publication.
2. Fusionner la PR par commit de fusion et relever son SHA. Les neuf workflows susceptibles de programmer ou modifier des contenus restent manuels ou planifiés. Les changements de code déclenchent la validation isolée. Les lectures opérationnelles du marketing et de la réconciliation disposent de leurs propres déclencheurs sur main. La pause de publication ne coupe pas ces lectures.
3. Vérifier la validation sur main et les journaux. Ne pas interpréter une exécution ignorée ou un quota expiré comme une confirmation de programmation. Contrôler les reçus, intentions en attente, éventuels doublons et calendriers. Si la lecture de la file reste impossible, conserver la pause et signaler le blocage.
4. Rétablir la valeur de pause uniquement lorsque les conditions de validation du propriétaire sont réunies. Contrôler la prochaine exécution de chaque format et distinguer préparation, programmation, envoi et diffusion observée.

## Retour arrière

Maintenir la pause. Partir de la tête courante de main sur une branche de retour. Exécuter `git revert -m 1 SHA_DE_FUSION` uniquement pour un commit de fusion dont le premier parent est l’ancienne main. Conserver les reçus et journaux produits depuis. Inspecter le diff, tester puis intégrer par PR après autorisation. La version antérieure peut réagir à un push, donc contrôler à nouveau la pause. Un retour Git ne modifie pas la file externe. Ne rien renvoyer, supprimer ou reprogrammer sans réconciliation et validation.

## Qualification opérationnelle du 12 décembre 2026

Objectif à coût nul : semaine complète, recherche autonome et reprise sûre. Aucune fusion, programmation ou publication autorisée. Base 9ae8e61, départ 6a76477 (69 commits). Validation PR 48913113738 réussie, 592 tests dans le journal GitHub.

- Échecs planifiés sur la base, identifiés dans Actions : 48808935203 (couvertures BD), 48822771226 et 48811232376 (test CC0), 48860961369 (Top 200 incomplet), 48876441910 (BufferError sans cause détaillée). Les correctifs VNext ne sont pas déployés.
- Sonde publique locale Python 3.12 avant modification : 11 pistes Actus et 3 documentaires relues en mémoire temporaire. Copie isolée, 6 portails et 8 pages directes, zéro candidat, zéro fait. Ces pistes ne constituent pas des preuves.
- Extension du ciblage aux preuves structurées en attente et recoupement sur les pages déjà téléchargées, sans requête supplémentaire par page. Deux tests de test_preuves_persistantes réussis, avec contrôles négatifs.
- Suite immédiate : contrôler le stock réel isolé, diagnostiquer la lecture Buffer sans données sensibles, tester la semaine et les suites de production. Vérifier les validations du dernier SHA avant déploiement.

### Après 6d08cf8

- Photothèque : transmettre la mémoire lors de la création de session HTTP et interrompre un dossier sans couverture obligatoire. Essai réel isolé de huit sujets puis relecture dans un nouveau processus : Commons +0000+000+0+, Openverse et LoC huit erreurs chacun. Le plan conserve Commons en tête et reformule pour les deux autres. Stock toujours 5/10.
- Réconciliation : diagnostic par catégories fermées sans corps HTTP ou GraphQL. Aucune connexion Buffer réelle. Compilation réussie et suite locale de 595 tests, 594 réussis, un ignoré.
- Les deux articles du journal manga donnent désormais 200 fiches chacun. Collecte manga au 6 décembre recoupée avec Bédé.fr. BDZoom au 29 novembre. Comics : seulement une fenêtre glissante de 30 jours. Actus : 15 pistes. Story et Reel en attente de parent, marketing sans mesures confirmées.
- Suite immédiate : reprendre le rendu manga avec les gabarits dans la copie isolée puis traiter le rendement documentaire. Semaine simulée uniquement.

### Qualification après f029846

- Validations GitHub 48918663094 et 48918667649 réussies. Voix réelle Siwis avec Piper 1.3.0 : test isolé réussi après installation temporaire du modèle épinglé.
- Copie sans programmation : BD au 29 novembre, 7 couvertures et 8 pages. Manga au 6 décembre, 6 couvertures sans les fournisseurs supplémentaires puis 7 et 8 pages avec les options du workflow. Romance Dawn retrouvé par ISBN exact sur ActuaLitté. Score 77,11/100, 74 genres incertains, Top reconstitué uniquement.
- Pause de quatre heures après quatre erreurs consécutives du fournisseur photo. Une variante ciblée utilise le budget libéré. Essai sur six dossiers au maximum, toujours 5/10. 87 tests anecdotes réussis.
- Blocage des redirections entre organismes et pagination avant récupération des libellés Wikidata. Six tests de découverte structurée réussis. Essai public de l’index encore en dépassement de délai, aucun gain établi.
- Suite immédiate : relire les actions persistées par le pilote isolé, vérifier le rendement après reprise et les validations de cette tête. Aucun déploiement.

### Après 58a2534

- Deux validations GitHub réussies sur 58a2534. Le pilote isolé a mémorisé huit tâches, 21 sources et 24 pistes. Aucun des huit travaux ne repart immédiatement à la relecture. Semaine simulée réussie. Sur les pistes Actus du pilote, quatre articles analysés, sélection de cinq refusée. Les lectures Buffer réelles restent à qualifier.
- Classement documentaire recalculé au chargement, priorité transmise au lecteur. 30 pistes conservées sur 40. Huit pages lues sans erreur, zéro candidat. Nouvelle recherche par relation sur domaine autorisé en l’absence de premier candidat, dans le budget existant. Essai Dupuis sans résultat, DDG en erreur. Aucune anecdote nouvelle corroborée.
- Suite locale avec Siwis : 599 tests réussis. Ensuite, rejet des mentions d’auteur inconnu pour CC BY y compris en cache. Cinq tests d’intégrité et deux tests d’attribution réussis. Le contrôle a ramené le stock de six à cinq. Le moteur a remplacé le portrait non attribué du dossier peanuts-woodstock-festival par une photo créditée Orange County Archives. Relecture réelle des preuves du dossier, stock isolé 6/10. Les médias d’essai ne sont pas déployés.
- Prochaine action : vérifier les deux validations de tête, puis reprendre la collecte sur le prochain lot de sources autorisées et vérifier les périodes Comics. Garde-fous inchangés. Aucun accord de déploiement demandé.

### Point de reprise opérationnel · code 27de601

Les deux validations 48919416894 et 48919421269 sont réussies. Le journal du push indique 600 tests, 599 réussis et un ignoré. La sonde a relu 4 pistes Actus et 13 pistes documentaires. Les résultats d’essai restent isolés de la production.

- Collecte Actus complète après l’essai sur les seules pistes : sélection de cinq sujets provenant de trois sources, légende de 474 caractères. Illustrations et publication non qualifiées.
- Comics : rendus de 6 et 8 pages avec 5 et 7 couvertures. Les deux légendes signalent les 30 jours glissants de BDFugue. Ne pas interpréter les identifiants de cadence comme une confirmation de la semaine ou du mois civil.
- Stories : adaptation locale des quatre premières pages BD, manga et Comics au format 1080 × 1920, marges de 80 px et 385 px. Aucun parent réel consulté dans Buffer. Reel complet sur parent réel, mesures marketing, lecture Buffer et semaine en exploitation restent non démontrés.
- Prochaine action précise : à la prochaine fenêtre admissible de collecte, exécuter le pilote sans publication en copie isolée avec son état précédent. Contrôler les candidats de collecte_directe_etat.json et les preuves en attente, puis le passage au lecteur de la première piste ciblée de priorité 9. En cas de nouveau délai Wikidata, tester séparément chaque relation P138 et P144 dans le même budget. Recontrôler le stock par restauration. Cibles encore non atteintes : anecdote autonome corroborée et dix dossiers prêts.
- Dans cet environnement, absence de clé et d’identifiant de canal Buffer. Le prochain diagnostic réel doit provenir d’une lecture autorisée de la file. Ne pas lancer un workflow de mutation. Pas de déploiement.

## Renouvellement documentaire · départ a6915da

Objectif : deux découvertes corroborées et illustrables sans assistance. Copie isolée avec 40 pistes, 75 liens secondaires, 39 visites et aucun candidat en attente. Aucun contenu d’essai vers la production.

- Extraction de neuf familles d’événements, dates, acteurs et contexte explicites, refus des formulations incertaines, contradictions et copies. Conservation des extraits et recherche nominative automatisée. 37 tests ciblés réussis (événements, autonomie des anecdotes, preuves persistantes, autonomie transversale et filtrage).
- Même lot réel avant/après, huit organismes, huit pages accessibles. Avant : zéro candidat. Après : 168 phrases, trois pages avec signaux, quatre sans signal, une sans texte, deux signaux incomplets et un candidat. La coupure après une initiale masquait une correspondance datée. Le moteur a extrait la lettre de Charles M. Schulz à Walt Kelly en 1954 sur https://libguides.mnhs.org/schulz/primary et interrogé les moteurs sur les deux noms et « letters ». Zéro résultat, erreur DDG, une preuve en attente, zéro promotion. Aucune saisie manuelle de fait.
- Suite : mesurer les rejets des autres étapes, réorienter les lectures vers les liens déjà conservés et contrôler la photothèque sans forcer les temporisations.

### Suite du renouvellement après e1669c5

- Le lecteur reprend les liens interinstitutionnels et les priorités mémorisées. Les requêtes alternent catégories et formulations. Chaque extrait doit permettre de reconstruire le fait. L’index en délai dépassé est réutilisé pendant sa temporisation, puis P138 et P144 alternent si les délais persistent. La variante ciblée a été testée hors ligne, pas encore validée par une réponse publique.
- Deuxième lot isolé : 3 portails accessibles sur 4 (HTTPError sur www.loc.gov), 8 articles accessibles sur 8, 205 phrases, 2 pages avec indices incomplets, 5 sans signal, 1 sans texte exploitable. Le moteur a notamment relu une notice de la collection d’art du Schulz Museum sans y vérifier la correspondance. Aucun candidat supplémentaire. Le rapport de collecte distingue désormais lectures de portails, pages de preuve et index réutilisé.
- Total sur les deux lots directs : 16 pages accessibles sur 16, 373 phrases analysées, 5 pages avec indices, 1 candidat conservé après redémarrage, zéro recoupement, zéro nouveau fait vérifié, zéro retenu, zéro nouvelle image et zéro dossier lié aux découvertes. Les filtres éditoriaux n’ont reçu aucun nouveau fait corroboré.
- Stock restauré : 6 dossiers sur 10, 18 images. 14 sujets en délai après échec, 2 différés après plafond de requêtes. Les motifs enregistrés mentionnent notamment les droits pour 8 sujets et HTTP pour 5 autres. Le cache local de recherche contient 16 images relisibles, sans combinaison nouvelle de trois scènes distinctes et pertinentes pour les 16 sujets. Le rapprochement erroné entre « Franklin », « Peanuts » et des fruits secs a été corrigé. Aucun délai forcé. État de qualification isolé, sans import vers les registres de production.
- Prochaine action : au prochain cycle admissible relire le candidat evt-928a5e0e9072b012f783aef3, contrôler le résultat de la variante avec année et le rejet des sources non indépendantes. Suivre collecte_rapport.json, autonomie.json et stock_photos_rapport.json. Les résultats temporaires de qualification ne sont pas un stock déployé.

### Essai automatique limité à la recherche, préparé et désactivé

1. Uniquement après autorisation explicite, relever les valeurs initiales et la tête de main. Suspendre d’abord les workflows de mutation de l’ancienne version, vérifier l’absence de jobs actifs ou en attente. Placer ILLYADERA_PAUSE_PUBLICATION et ILLYADERA_ESSAI_DOCUMENTAIRE à 1 avant toute intégration autorisée. Les anciens workflows ne connaissent pas nécessairement les deux verrous. Ne jamais relancer un ancien job de publication.
2. Sur cette version les neuf jobs de mutation sont bloqués par chaque verrou. L’essai exclut également les audits Buffer et marketing connectés. Seul le pilote de la photothèque doit écrire les données de recherche. Il ne reçoit aucun secret Buffer. Son jeton GitHub contents: write permet techniquement une écriture du dépôt, vérifier la protection de branche et les droits du bot. Le filtrage des chemins est applicatif. Les diagnostics sans écriture restent possibles.
3. Étape initiale : contrôler le premier déclenchement (push sur les chemins concernés ou manuel), les fichiers modifiés et le rechargement. Puis observer les cycles de 05 h 43 et 14 h 43, heure de Paris, en concurrence sérialisée. Vérifier dates, preuves, droits, progression et refus. Le pilote supervise aussi les entrées des autres modules sans programmation. Ne pas compter les pistes comme des faits.
4. Retour arrière : désactiver le workflow photothèque, attendre l’arrêt, garder la pause, conserver les journaux, restaurer uniquement les fichiers documentaires concernés par un commit contrôlé si nécessaire. Pour un retour de code, maintenir les workflows de mutation désactivés et suivre la procédure de retour arrière ci-dessus. Ne rétablir aucune diffusion sans accord. Aucun changement de variable, exécution sur main, fusion ou déploiement effectué.
5. Contrôles locaux : 15 YAML chargés. Dans un dépôt temporaire sans remote, le script de filtrage a accepté le différentiel de la mémoire réelle et refusé séparément programmes.json et intentions_tops.json. Les droits effectifs d’écriture sur main n’ont pas été exercés.
- Tests ciblés finaux : 9 tests événements et garde-fous, 6 découverte structurée, 6 filtrage, 12 reprise, 1 sécurité workflow réussis. Compilation et suite locale complète Python 3.12 avec modèle vocal disponible : 609 tests réussis, aucun ignoré, 76,898 secondes.

## Finalisation · essai verrouillé dans le code

Cette procédure remplace le prérequis des variables pour cette version. Base main 9ae8e61 publique non protégée, PR brouillon, permissions du compte admin mais API des variables et permissions Actions inaccessible (403). Onze jobs, dont les neuf de mutation et les deux lectures connectées, portent un verrou constant false. Les quatre jobs encore possibles n’utilisent aucun secret Buffer. Le pilote accepte uniquement les dépôts publics sur main hors push et conserve le contrôle de pause si la variable d’essai a été activée. Validation locale des 15 jobs YAML et test du verrou réussis. Aucun changement de production.
Avant intégration autorisée : neutraliser les anciens déclencheurs, vérifier et vider les anciennes exécutions de mutation, y compris la Story 47900235051 signalée queued. Ne jamais annuler à l’aveugle une action en cours. Si impossible, ne pas intégrer. Après validation GitHub du SHA et accord explicite, fusion contrôlée puis essai du seul pilote et vérification de la persistance. Retour arrière en suspendant le pilote, sans réactiver les anciens déclencheurs. Programmation et publication exigent un accord et un changement de code distincts.

### Accord d’essai reçu le 12 décembre 2026

Le propriétaire autorise uniquement la fusion et l’essai sans diffusion après CI et vérification des verrous. Neuf workflows de mutation suspendus (disabled_manually). GitHub a refusé les deux annulations de la Story 47900235051, HTTP 409, queued depuis le 7 décembre, zéro job créé. Accord complémentaire explicite de poursuivre si elle demeure sans aucun job lancé et si tous les verrous sont vérifiés. Cette Story charge main. La CLI Story sous Actions et le transport HTTP direct vers Buffer sont désormais bloqués avant appel.
- Pilote : deux dossiers maximum par cycle en copie sans Git, préparation à quatre jours, mémorisation par créneau, récupération bornée, Story issue du parent et Reel du mercredi, réutilisation des sujets d’actualité admissibles. Les dossiers en revue ne sont pas diffusables. Le workflow conserve les empreintes, les fichiers temporaires restent hors de main.
- Sept créneaux du 12 au 18 décembre contrôlés en copie isolée. 46 pages, sept Stories et un Reel de 32,87 secondes, 986 images, 11 plans, trois gravures du Met, 55 mots alignés sur 78, repli par groupes sur le reste. Détails et empreintes dans docs/validation_isolee.json. Actus : quatre visuels sans droits renseignés. BD à revalider pour la date, manga reconstitué, Comics glissants. Aucune mesure marketing disponible. Aucun nouveau fait promu.
- Trois tests ciblés réussis. Vérifier les deux CI sur la tête, les 11 verrous, la base, la file, puis intégrer et lancer uniquement la photothèque si les conditions convenues sont réunies.

### Intégration effectuée le 12 décembre 2026 — état prioritaire

- Objectif en cours : essai autonome sans diffusion. Sur 8f43a03, 612 tests locaux réussis en 78,152 s et deux validations Actions réussies (48923432281 et 48923438626). Contrôle juste avant fusion : onze verrous, neuf suspensions, Story 47900235051 toujours sans job, base 9ae8e61.
- PR 26 fusionnée sur accord limité. Arbre de main 01e7b3b identique à 8f43a03. Audit Buffer et marketing ignorés sur push. Le stock relu sur cet arbre donne 1 dossier prêt sur 22 faits disponibles, zéro autonome. Les six dossiers locaux ne sont pas importés.
- Essai Actions 48923726983 déclenché manuellement sur main. Prochaine action : vérifier la sauvegarde par le robot, recharger le registre et les images depuis un nouvel export de main et comparer les objectifs. Ne pas redéclencher à l’aveugle. Horaires prévus 05 h 43 et 14 h 43 Paris. Les mises à jour de ce journal après fusion restent sur la branche de travail. Aucune diffusion autorisée.

### Premier cycle réel sur main et correction Comics

- Validation du push 48923702106 réussie. Pilote manuel 48923726983 terminé le 12 décembre de 03 h 12 à 03 h 15 UTC. Commit automatique 2378ffd, 31 fichiers exclusivement dans anecdotes_state. Après export Git vierge, reserve() retrouve les 4 dossiers déclarés sur 10 (12 images), contre 1 initialement. Memory réimporte les dix actions et le contrôleur ne relance aucun doublon. Prochain déclenchement naturel à observer.
- 4 portails accessibles, 7 pages directes sur 8, 175 phrases, 3 signaux incomplets, 4 pages sans signal, loc.gov HTTP 403. Zéro nouvelle anecdote corroborée. Astérix du 12 issu de la banque existante, dossier vérifié. État de la réserve distinct de la capacité à renouveler les sujets.
- Le succès Actions masquait une erreur Comics mensuel du 13. Reproduite avec les paramètres du job sur le nouvel export. Le chemin relatif issu de run_one échouait dans relative_to(ROOT). Correctif sur la branche de travail : résolution et confinement avant ouverture, origine fichier/ligne des erreurs, échec Actions sur nouveau dossier en erreur après copie des résultats, sauvegarde always maintenue. Relecture réelle du rendu corrigé, huit pages distinctes et Story vérifiée. Le relevé du 12 est glissant sur 30 jours et impose une revue.
- Déclenchement naturel confirmé à 06 h 08 UTC, run 48939969446, job 150522275934 arrêté avant collecte. La mémoire des échecs de fournisseurs influençait les réponses simulées du test Angoulême. Même erreur dans la suite locale de 613 tests (612 réussis). Injection d’une mémoire temporaire dans les recherches simulées et isolation du créneau du test de reprise. Les 17 tests du précontrôle passent sur la copie contenant le stock réel. Prochaine action : vérifier le nouveau cycle isolé depuis 2378ffd et les validations du correctif. Toute nouvelle fusion nécessite un accord.

### Reprise du cycle du 12 décembre — correctif 42ff144

- PR 30 validée par les runs 48959169564 et 48959188769. Sur la PR, 613 tests dont un ignoré et aucune erreur. Onze verrous et neuf suspensions vérifiés. Fusion soumise à accord.
- Cycle isolé depuis le stock 2378ffd, reprise automatique du Comics du 13 et Actus du 14, huit et six pages avec Story. Revue nécessaire pour période glissante et quatre images sans droits renseignés. Le dossier du 12 a été conservé. Aucun nouveau fait corroboré sur 230 phrases. Le stock reste à quatre.
- Suite séparée sur illyadera/reprise-archives. Le journal du premier pilote montre deux planches sur trois récupérées puis une indisponibilité temporaire effacée par le repli multi-source. Préserver ce motif pour le délai court de quatre heures. Cinq tests de continuité réussis. Dans une copie isolée avec simulation du statut temporaire uniquement, le collecteur a récupéré réellement la planche manquante. Cinq dossiers relus, quinze images. Aucune modification du stock GitHub par cette expérience.
- Action suivante : après accord et nouveau contrôle, intégrer uniquement la PR 30 et vérifier le lancement du pilote. Le correctif archives reste distinct.

### PR 30 intégrée le 12 décembre 2026 à 09 h 54 UTC

Accord du propriétaire limité à la correction des cycles, collecte et dossiers isolés sans diffusion. Sur 42ff144, deux validations Actions réussies (48959169564 et 48959188769). Quatre tests de protection et de reprise réussis juste avant fusion. Onze jobs verrouillés, neuf workflows suspendus, aucune autre exécution active que la Story 47900235051 toujours queued avec zéro job. Arbre de main 30c0f58 identique à la PR. Le correctif archives 4aeac74 reste exclu. Le déclencheur push 48960209228 a ignoré la collecte comme prévu. Prochaine action : relever le premier événement schedule du pilote après la fusion, contrôler ses journaux, le diff depuis 30c0f58 et relire le stock dans un export vierge. Ne rien programmer ni diffuser.

### Essai 48982082047 sur 30c0f58 et suite de qualification

- Aucun cycle actif à 13 h 52 UTC, déclenchement manuel. Précontrôle photo et collecte réussis. Échec Actus avant illustration, collecte.py ligne 230. Comics du 13 repris en revue sur période glissante. Sauvegarde e1abdf0 réussie malgré l’erreur, uniquement 42 fichiers anecdotes_state. Export neuf relu, 4 dossiers prêts sur 10, 12 images, 22 faits disponibles. Huit organismes, 231 phrases, quatre pages avec signaux incomplets et zéro nouvelle anecdote corroborée. Neuf suspensions, ancienne Story sans job, aucune trace d’opération Buffer ou Instagram dans les journaux du pilote. Le passage programmé reste à constater.
- PR 31 distincte, validation 48982105622 réussie, autorisation demandée. Ne pas intégrer sans réponse. Préserver la version du journal la plus récente lors de la réunion des branches.
- Suite en branche : correction de la perte des objectifs textuels à la relecture. Le superviseur rapproche calendrier, reçus locaux, indicateurs marketing et empreintes des parents, Stories et Reels. Les simulations ne valent jamais reçu. En cas de conflit, réconciliation sans renvoi. Aucune mesure marketing inventée. Préparation du mercredi alignée sur les 120 heures de la planification. Cinq tests de contrôle réussis.
- Reprise isolée avec index complémentaires des mêmes sources. Actus 14 décembre six pages et quatre droits à revoir. Manga du 15 sept couvertures et revue. Reel du 16 32,97 s, trois archives, onze plans, 58 mots alignés sur 78 avec HF_HOME pointant vers le cache local. Revue des sous-titres obligatoire. Le premier essai sans cache accessible avait zéro mot aligné.
- Prochaine action : contrôler la CI de la branche et le prochain événement schedule. Ne pas recopier le stock isolé dans main. Toute fusion requiert un accord.

### Qualification complémentaire sans diffusion

- Validation 48982655692 réussie pour 90ba067. Relecture hors connexion des reçus sur quatorze jours : des anecdotes occupent les créneaux réservés BD du 4 et Actus du 7 décembre, la Story du 4 pointe vers l’anecdote. Les classer en réconciliation sans renvoi, sans présumer de la diffusion. Le diagnostic historique BufferError est insuffisant pour conclure sur les droits du compte. Aucun accès Buffer autorisé.
- Essai de tri croisé entre les organismes, les indices et les titres d’archives. Export e1abdf0, huit lectures accessibles, quatre pistes croisées, 170 phrases, cinq pages avec signaux incomplets et zéro fait. Écarter les lettres d’information des sources de correspondance. Pas de nouvelle anecdote admissible. Ne pas élargir les critères de preuve.
- Neuf tests documentaires et vingt-deux tests d’autonomie réussis. Prochaine action : vérifier la validation de la PR de coordination sur les fichiers réels et traiter séparément la PR 31 après accord. Aucune activation des workflows de diffusion.

### Intégration autorisée des PR 31 et 32

Synchronisation sur e1abdf0. Les deux historiques ci-dessus sont conservés intégralement, les indications de prochaine action anciennes sont historiques. Contrôle du stock et des workflows par comparaison Git. L’ancien échec de sélection Actus est repris une seule fois après correction. Pour le repli ancien qui masquait une panne d’archives, la reprise exige deux originaux déjà contrôlés, quatre heures écoulées et une nouvelle validation du lot complet. Dans une copie vierge de e1abdf0 avec les correctifs, récupération effective du cinquième dossier, relecture à cinq et aucune seconde reprise éligible. Prochaine action après les deux validations et intégrations successives : un seul pilote sur main, relecture depuis Git des résultats et contrôle des incidents sans diffusion.

### Intégrations réalisées le 12 décembre 2026 à 14 h UTC

Les deux branches ont été synchronisées sur e1abdf0. Historique documentaire commun conservé une fois, puis ajouts des deux branches réunis sans suppression. PR 31 fusionnée en 0924b1c après validation 48984594897. Validation main 48984773445 réussie. PR 32 resynchronisée sur 0924b1c puis fusionnée en f9189c8 après validations 48984786946 et 48984792960. Avant chaque opération, onze jobs verrouillés, neuf suspensions et aucun job pour la Story 47900235051. Empreinte Git du dossier anecdotes_state identique sur e1abdf0 et f9189c8, f011c7448523b59943d7a5b849b8f04612783d91.

Essai unique déclenché sur main à 14 h 22 UTC, run 48985002935. Le push a ignoré la collecte conformément au verrou. Pour les seize lectures directes antérieures du 12 décembre, dix rejets sans relation datée, quatre relations incomplètes, un indice incertain ou négatif. Les deux fichiers de preuves candidates sont vides. Vérification complémentaire isolée du seul indice nominal réutilisable des visites, zéro résultat du moteur web et erreur ValueError pour DuckDuckGo. Aucun fait ajouté manuellement. Aucun accès Buffer ou Instagram autorisé.

### Résultats réels du pilote 48985002935

Validation après fusion 48984989713 réussie. Pilote manuel unique en échec sur les Actualités du 14 décembre après 1 min 23 s. La sauvegarde et le dépôt de l’artefact ont réussi. Commit automatique dea7702 sur main, cinq fichiers exclusivement dans anecdotes_state, dont la troisième planche de Little Nemo et sa notice. Dans un nouvel export Git, quinze images pour cinq dossiers, trois originaux distincts de 1905 contrôlés (5 novembre, 12 novembre, 10 décembre), empreintes et licences conformes. Après relecture, stock déclaré et restauré identiques, mémoire intégralement conservée. Zéro nouvelle anecdote autonome. La collecte documentaire du 13 h 52 reste dans son délai de six heures.
Le superviseur a repris les Actualités sans bloquer la préparation manga du 15 (huit pages, Story, revue pour 74 genres incertains). Les empreintes des trois parents réussis concordent avec leurs Stories. Les rendus isolés ne sont pas conservés sur main. Prochaine échéance proposée, anecdote et Reel du mercredi 16. L’échec Actus a atteint deux tentatives. Huit sources, zéro piste ActuaBD, cinq articles avant filtre final, pas de sélection valide ni recherche d’image. Prochaine action : qualifier une alternative de collecte en copie isolée sans nouveau pilote. Neuf suspensions toujours en vigueur, Story historique sans job, aucune trace d’appel Buffer ou Instagram dans les logs.

### Reprise Actus proposée après le pilote

Sans nouveau lancement du pilote, exécution isolée du module Actus sur l’export de dea7702. En supprimant intégralement ActuaBD, le vivier reste insuffisant. En simulant l’indisponibilité des trois index ActuaBD de la collecte initiale, le nouvel accès aux brèves puis la pagination Manga-news ont permis de relire cinq articles réels du 7 au 11 décembre sur trois sources, produire six pages distinctes et contrôler la Story par empreinte. Quatre droits à revoir. Aucune preuve que les chemins alternatifs seront accessibles depuis GitHub. Quatre tests de récupération réussis. Une seule reprise sur ancienne erreur de sélection après six heures, puis arrêt en cas de nouvel échec. Prochaine action : accord de fusion distinct du correctif Actus après CI. Ne pas relancer le pilote manuellement sans accord.

### PR 33 intégrée et atelier privé du 12 décembre

- Fusion autorisée b59ca29, validations 48985567294, 48985593860 et 48986223514 réussies. Onze verrous et neuf suspensions vérifiés avant intégration, zéro job pour la Story ancienne. Essai du module Actus seul sur export de main après fusion avec les sources accessibles, récupération par les index complémentaires, cinq sujets, six pages, Story et quatre mentions de droits absentes. Le prochain passage planifié GitHub est distinct.
- Règle du propriétaire : en préparation privée, une licence absente ou incomplète reste informative. Conserver les preuves, l’authenticité, les dimensions, les contrôles d’accès et la diversité. Aucune diffusion autorisée. Les fichiers sources de l’atelier ne doivent jamais être ajoutés au dépôt ni aux artefacts publics.
- Atelier dans une copie locale dédiée hors Git en mode 0700, sans jeton Buffer ou GitHub. Depuis cette copie, lancer python -m preparation_privee CYCLE pour le contrôleur complet ou remplacer CYCLE par ACTUS, PHOTOS, DOCUMENTS, MANGA, BD, COMICS_HEBDO, COMICS_MENSUEL, ANECDOTE ou REEL. Conserver la même copie pour la mémoire, les fichiers originaux binaires et leurs notices dans originaux. Les téléchargements sont identifiés avant conversion, avec une notice par provenance. Les anciens fichiers déjà convertis ne sont pas rebaptisés originaux. La conservation dépend de la persistance du volume privé. Les workflows publics ne reçoivent pas les médias privés.
- Résultat privé : 7 dossiers photo relus sur 10 contre 5 dans main. Deux récits Peanuts déjà vérifiés illustrés. Carrousel de cinq pages, Story et Reel de 24,73 s avec trois archives, neuf plans, 52 mots alignés sur 68 et décodage complet réussi. Quatre images Actus sans mention de droits incorporées à la préparation. 170 phrases documentaires, aucune anecdote nouvellement corroborée. Trois essais ciblés de séparation réussis. Prochaine action : vérifier la validation GitHub de la branche et le prochain passage programmé de main. Une nouvelle fusion requiert un accord.

### Renouvellement à partir des sources privées

Le contrôleur de préparation relit les pages HTML conservées de la semaine après vérification SHA-256. Il oriente les liens pertinents vers la file documentaire sans en faire des preuves. Cinq nouvelles pistes extraites localement puis lues sur les sites de la BnF, de la Cité et du Centre belge, 195 phrases, aucun candidat complet. Quatre tests de préparation privée réussis. Le renouvellement des faits demeure bloqué en amont de la corroboration. Les deux nouveaux dossiers photo utilisent des faits existants. Prochaine action : intégrer la PR 34 exclusivement après autorisation. Ne jamais transférer le répertoire privé dans le dépôt public.

### 12 décembre 2026 — après PR 34
Fusion autorisée 3cff0334 après contrôles de diffusion, validation main 48987583671 réussie. Le pilote 48987695263 échoue sur le Reel du 16 (FileNotFoundError). Qualifier séparément les Actualités sur GitHub puis reprendre le montage. Dépôt privé à créer, erreur 403 du connecteur. Aucun original transféré.

### Stockage et relance du 12 décembre
Le dépôt dédié privé a été contrôlé en lecture et écriture. Sauvegarde 207cdee9 puis restauration depuis GitHub dans une extraction neuve, 585 fichiers, SHA-256 conformes pour 89 originaux, 6 + 5 pages, 2 Stories et le Reel décodé intégralement. Réserve relue 7/10, 22 faits dont zéro autonome. Commandes hors atelier avec gh authentifié, python -m autonomie.coffre restaurer CHEMIN puis sauvegarder CHEMIN après préparation sans identifiants. Le premier essai Actus GitHub 48987964201 échoue en sélection. Diversifier les rédactions et les annonces puis confirmer le montage avec FFmpeg et FFprobe.

### Qualification du 12 décembre — seconde passe
GitHub 48988603316 réussi sur cc789b6. Actualités du 14, cinq sujets, trois rédactions, cinq images validées, six pages et Story. Atelier restauré depuis GitHub, premier passage documentaire 12 organismes et 1 piste, second passage 1 lecture et 1 récit corroboré sur Apollo 10. Page NASA ajoutée aux entrées par le développeur, confirmation retrouvée par le moteur au Schulz Museum grâce au nom secondaire. Photothèque privée 8/10 dont ce nouveau dossier, 3 originaux NASA, carrousel de cinq pages et Story préparés. Le lanceur python -m autonomie.atelier restaure, prépare sans identifiants puis sauvegarde. Aucun déclencheur privé activé. Prochaine vérification sur GitHub du montage et nouvelle restauration des classements.

### Semaine rechargée depuis le dépôt privé
Commit privé 4f4066d7 restauré hors Git, 778 fichiers et 122 originaux contrôlés. Sept dossiers du 12 au 18 décembre, 46 pages, sept Stories, un Reel décodé intégralement. Supervision après redémarrage, huit dossiers photo et une anecdote autonome illustrée. Revue nécessaire pour les deux périodes comics glissantes, la BD du 23 au 29 novembre, le manga reconstitué (74 genres incertains) et les sous-titres du Reel (52/68). Marketing en attente de mesures, huit indicateurs et six liens partagés. Trois tests locaux du coffre et du recoupement réussis. Lancer le cycle depuis une extraction neuve, sans jeton dans le moteur, puis vérifier sa sauvegarde.

### Découverte sans URL de récit fournie et essai du lanceur
Retrait du lien NASA saisi pendant le développement. Rejeu du collecteur sur une copie de la banque publique sans le récit. Première rotation de douze pages, zéro. Deuxième rotation de douze pages, un récit confirmé, le même Apollo 10, sans double comptage. Le programme extrait les noms, parcourt les références de notices en anglais et français, puis relit exclusivement les institutions autorisées pour établir les preuves. Une lettre reste non corroborée. Cycle privé local complet après réduction de l’extraction Git, 778 fichiers sauvegardés et mémoire relue sur GitHub fe3de864. Les créneaux existants et délais ont évité une seconde production. GitHub 48989225789 valide 621 tests puis le montage réel de 32,7 s, 11 plans, 3 archives, alignement partiel 55/78. Planification privée autorisée sous quota gratuit, à installer après validation du code figé.

### Premier lancement privé et galerie manga
Le workflow privé installé au commit da744fdb à 06 h 17 UTC est limité à 26 minutes sans artefact. Exécution 48990168938 arrêtée avant restauration malgré Contents write. Conservation des contrôles de dépôt et vérification Git par simulation de push pour le jeton du job. Six tests ciblés réussis. Une nouvelle collecte des images rattachées à l’identifiant exact des fiches officielles Tezuka a porté le stock local à 10 avec Astro et Black Jack, trois illustrations distinctes chacun. À confirmer après synchronisation et redémarrage.

### Point de reprise du 12 décembre 2026 à 15 h 19 UTC
Objectif en cours, préparer chaque jour une semaine sans aucune diffusion. PR 34 fusionnée. Main publique 7859270, neuf workflows de diffusion désactivés et ancienne Story à zéro job. Aucun appel de programmation ou de publication effectué.

- Version 01c04d8 validée sur GitHub par 48990392999, 627 tests réussis. Reprise privée automatique après installation du nouveau collecteur, 8 puis 10 dossiers prêts, 23 faits dont un nouveau recoupé et illustré. Lien NASA retiré des points d’entrée, redécouverte vérifiée.
- Déclencheur privé actif à 06 h 17 UTC, un seul job Linux standard limité à 26 minutes, sans cache ni artefact. Version figée 01c04d8. Le lancement manuel de qualification 48990589050 a réussi en 33 secondes après correction du contrôle Git. Restauration et sauvegarde des 806 fichiers, commit privé 58827126. Index et mémoire relus depuis GitHub, empreinte mémoire conforme, 130 originaux, 46 pages, sept Stories, un Reel. Aucun nouveau dossier dû lors de ce redémarrage, aucune répétition de la semaine. Le premier déclenchement par horloge reste à observer.
- À revoir avant toute diffusion, périodes des classements, incertitudes manga, alignement des sous-titres, absence de métriques marketing et réconciliation Buffer non connectée. Le récit Apollo 10 est unique. Ne pas compter les relectures comme de nouveaux récits.
- Prochaine action, contrôler le premier événement schedule du dépôt privé, comparer position_annuaire, nouvelles preuves, réserve, supervision et empreintes au commit 58827126. L’atelier utilise une version figée. Toute actualisation exige une version testée et un contrôle de confidentialité. Aucune nouvelle fusion sans accord.

### 12 décembre — protection Instagram et production
PR 35 fusionnée sur 1ed8c8b2, validation main 48991236102 réussie. Atelier synchronisé au commit privé c2d6127c. Le job 150686999882 a vérifié le SHA intégral et restauré 806 fichiers, dix dossiers, zéro nouvelle création. Il ne prouve pas une cadence quotidienne.

Le propriétaire signale un refus Instagram pour spam potentiel le 7 à 18 h, carrousel Doré. Le reçu PROGRAMME atteste uniquement l’ancienne programmation. Le dernier audit du 4 précède le refus. Parmi les 14 légendes enregistrées, 14 ont les mêmes quatre hashtags et 11 la même accroche. Sur les 84 images comparées dans 24 dossiers de travail, aucune page Doré strictement identique hors de son dossier. Ce corpus ne constitue pas un historique de diffusion. Cause exacte et état Instagram inconnus. Consulter dans Instagram Statut du compte, les notifications et le détail du refus dans Buffer. Consigner la décision humaine et les corrections. Aucune relance du contenu refusé.

Références consultées le 12 décembre, [publication Meta](https://developers.facebook.com/documentation/instagram-platform/content-publishing), [quota Instagram](https://developers.facebook.com/documentation/instagram-platform/instagram-graph-api/reference/ig-user/content_publishing_limit), [erreurs Buffer](https://support.buffer.com/articles/instagram-error-library-P7TDLmDSKm), [limites Buffer](https://support.buffer.com/articles/daily-posting-limits-kJ0JtpsdvD), [légendes](https://support.buffer.com/articles/scheduling-instagram-posts-reels-stories-and-notifications-3XA98S9Q5p), [médias](https://support.buffer.com/articles/ideal-image-sizes-and-formats-for-your-buffer-posts-JxHNGZFvf9). Les chiffres Meta varient suivant le produit. Aucune extrapolation sans quota effectif. Buffer indique 50 publications sur 24 h, Stories et Reels compris, et cinq hashtags dans la légende.

Branche de travail hors diffusion, intégration de la quarantaine, du journal et des contrôles de préparation. Essai privé du pilote de dossiers, deux nouveaux carrousels de cinq pages et deux Stories les 19 et 20 à partir de faits et visuels existants. Classement manga révisé, 16 incertitudes contre 74. Commit privé c2870be7, 941 fichiers. Prochaine vérification, recharger cet état, vérifier les créations et le non-renvoi. Ne pas modifier le déclencheur figé sur main avant nouvelle autorisation.

### 12 décembre — seconde reprise privée et protection du compte

La validation GitHub 49018810860 de cfb2317 a réussi. Après restauration des 941 fichiers, aucun créneau en double. Neuf dossiers contrôlés dont deux nouvelles compositions issues de faits existants, 56 pages, neuf Stories et un Reel. Nouvelle passe documentaire autonome, 11 pages accessibles sur 12, 282 phrases, une piste sans deuxième source, aucune nouvelle corroboration. Le 403 a été respecté. Réserve de 23 faits dont un autonome illustré et dix dossiers photo prêts.

Les deux périodes comics sont glissantes. BD et manga sont antérieurs à la semaine attendue du 7 au 13 décembre, encore inachevée le 12. Maintenir en revue. Les neuf répliques SRT reposent sur les durées vocales et les images du montage. Le fichier sous_titres.srt.txt est lu en format SRT explicite. Le surlignage reste à 52 mots sur 68. Sauvegarde privée 4a979e64, 964 fichiers restaurés et vérifiés dans un autre répertoire, neuf paquets reconnus par FFprobe. 25 tests locaux réussis sur la protection, les périodes, la revue du Reel, le marketing et la préparation privée.

Pour intégrer hors ligne un signalement, fournir à python -m protection_instagram sur l’entrée standard une liste JSON de reçus avec id, status et errorMessage. Ne pas versionner l’export brut. Vérifier manuellement Statut du compte et les notifications Instagram, consigner la décision et examiner la transparence de la voix synthétique. Aucun déblocage automatique. Le signalement du propriétaire ne prouve aucune restriction du compte. Aucun accès Buffer ou Instagram en production.

Prochaine action après validation et autorisation de fusion, synchroniser la révision privée puis observer le prochain cycle quotidien, vérifier les nouvelles sources de classement après clôture, le nombre de nouveaux faits corroborés et les empreintes des créations. La version programmée reste celle de la PR 35.

### 12 décembre — intégration nº 36 et suite éditoriale

Les deux contrôles de 87c74c4 étaient réussis, sans changement de workflow. Neuf workflows de diffusion désactivés et zéro job sur la Story résiduelle. Fusion autorisée c8dd0493, arbre identique à la PR, validation main 49035403461 réussie. Révision du workflow privé modifiée seule et relue au commit f009f918. Aucun déclenchement privé supplémentaire. Contrôle différentiel sur l’extraction privée, index distant relu, mémoire rechargée et 964 empreintes vérifiées avant reprise. Neuf dossiers relus, 10 dossiers photos, 23 faits dont un autonome illustré. Doré exclu à la sélection et à la préparation, renvoi interdit, état du compte inconnu.

Suite sur branche sans déploiement. Correction des rangs numériques comptés à tort comme hashtags dans quatre classements. Réévaluation des neuf dossiers sur copie privée, deux proximités comics et neuf rappels de transparence, aucun refus de sujet légitime. Une piste en attente ne bloque plus la rotation des annuaires. Essai sur 12 pages de 12 organismes, 359 phrases et aucune corroboration nouvelle. Les neuf rubriques supplémentaires vérifiées sur 16 EAN ramènent le nombre d’incertitudes manga à sept dans le recalcul isolé, sans modifier l’ordre. Le dossier privé enregistré garde son état antérieur. Nouvelle vérification des périodes après clôture, conservation du dossier en cas d’indisponibilité. Fusion des horodatages acoustiques complémentaires sans interpolation, aucun nouveau rendu du Reel. 41 tests ciblés réussis.

Prochaine action technique après validation et autorisation de la livraison suivante, vérifier les nouvelles périodes sur les relevés publiés après le dimanche 13 et mesurer les alignements du prochain Reel. La révision quotidienne reste c8dd0493 jusqu’à nouvel accord. Ne pas relancer Doré.

### 12–13 décembre — PR 37 intégrée, premier carrousel inédit en réserve

Fusion autorisée c389e0df, validation main 49036986120 réussie. Seule la révision du workflow privé a changé (2ae22ac7, version relue). Aucun lancement privé manuel supplémentaire. Pas encore de déclenchement schedule constaté. Premier horaire attendu le 13 à 06 h 17 UTC. Contrôle en lecture seule prévu à 08 h UTC. Point de comparaison privé eabb3580, conserver la distinction entre création, réemploi et restauration.

Le lot initial de 359 phrases comportait six pages sans signal, quatre signaux incomplets, une page sans texte et un candidat déjà connu. Les phrases isolées perdaient les dates des rubriques et les relations entre paragraphes. La branche relit les originaux intègres pour choisir des biographies, suit les renvois institutionnels et recoupe les étapes d’un parcours. La réserve photo pouvait auparavant bloquer tout nouveau sujet une fois dix dossiers disponibles.

Sur copie privée, départ des 964 empreintes vérifiées, essai ciblé du moteur et de la composition sans saisie d’URL ni de fait à l’exécution. Deux lectures institutionnelles, un nouveau récit corroboré sur le parcours de Schulz d’élève à enseignant, trois documents, cinq pages nouvelles hors calendrier. Le développement du modèle de lecture a utilisé ces sources. Pas de preuve de rendement régulier à ce stade. Réserve sauvegardée séparément dans le dépôt privé, index de 986 fichiers dont les données actives antérieures, puis extraction neuve. La branche reconnaît les deux récits autonomes illustrés, recharge la nouvelle composition et n’en recrée aucune à la reprise. La version quotidienne 37 conserve les fichiers, la lecture de cette réserve nécessite l’intégration suivante.

Relevés réels, BDZoom du 9 décembre couvre le 23–29 novembre, ActuaLitté le 30 novembre–6 décembre. Correction de la lecture des bornes BD. La pagination MDCU retrouve la semaine 49 sur la deuxième page et novembre sur la quatrième. Relecture de la semaine 49 réussie sur les cinq rangs datés. Seulement cinq rangs mensuels sur sept. Conserver les relevés glissants en revue. Pour le Reel existant, FFprobe reconnaît neuf répliques SubRip, texte complet et surlignage partiel de 52 mots sur 66 hors ponctuation. Pas de nouveau Reel. Les rappels de transparence restent visibles sans disqualifier le dossier.

77 tests ciblés réussis avant finalisation. Le contrôle complémentaire a détecté une régression de purge du cache hors atelier, corrigée en réservant la conservation renforcée à l’atelier privé. Prochaine vérification sur le premier cycle automatique, compter les nouveaux identifiants corroborés et les empreintes des créations réellement ajoutées. Ne pas fusionner la livraison suivante ni changer le workflow sans nouvel accord. Ne jamais réessayer Doré.

### 13 décembre — livraison sans envoi et qualification de bout en bout

PR 38 fusionnée sur dcfbe0b1, validation main 49038593426 réussie. Révision privée relue sur 38462232, même version. Neuf workflows de diffusion désactivés et ancienne Story à zéro job. Aucun déclenchement schedule observé à 01 h 21 UTC, avant l’horaire de 06 h 17 UTC. Contrôle différé prévu à 08 h UTC. Ne pas déclencher un second cycle pour remplacer cette observation.

Travaux groupés sur la branche. Le coordinateur reprend l’agenda existant, vérifie les empreintes des pages dans l’ordre et la légende, sépare les éditions de classement et les plans Actualités par date, réévalue le lundi et refuse les anecdotes insuffisamment recoupées. Les preuves hors ligne sont isolées des reçus opérationnels. Les créneaux expirés, les reçus locaux et les dossiers en revue ne sont jamais renvoyés. Le transport réel reste verrouillé.

Essai privé sur les neuf dossiers et leurs 56 pages. Programmation fictive à horaire personnalisé, relecture de la file et des médias, retard, déclaration d’envoi et preuve Instagram indépendante simulée. La perte de réponse après création retrouve une seule entrée. Une permutation des images rend le reçu discordant. Les refus de spam et restrictions suspendent les simulations suivantes. Aucun appel réseau pendant la relecture contrôlée. Les essais techniques avec horloge artificielle ne valent ni validation éditoriale ni publication.

BD et manga restent en revue pour décalage de période, manga également pour le genre. Les cinq actualités du 14 sont illustrées mais nécessitent encore la dernière collecte du lundi. Deux anecdotes anciennes ne présentent pas deux preuves reconnues. Avec une horloge d’essai, le moteur a remplacé celle du 20 par les cinq pages existantes du dossier Schulz, sans nouvelle découverte. L’ancienne composition a été archivée dans la copie isolée. Le dossier vidéo du 16 reste en revue. Sauvegarde et restauration locales de la copie d’essai dans un autre répertoire, 1 010 fichiers vérifiés. Aucune donnée fictive injectée dans le dépôt privé. 37 tests locaux ciblés réussis.

Action suivante, mesurer les créations du premier cycle planifié par comparaison des identifiants et empreintes à eabb3580. La nouvelle livraison reste à autoriser. Avant toute diffusion il manque un transfert des seuls médias finaux lisible par Buffer, la qualification du canal et de ses quotas, une lecture indépendante de publication Instagram et la décision humaine sur le statut du compte. Aucun accès Buffer ou Instagram en production. Maintenir le refus définitif de Doré.

## 13 décembre 2026 — après intégration de la PR 39

Objectif en cours — faire fonctionner le coordinateur privé jusqu’à la preuve de publication, en maintenant les envois interdits. PR 39 fusionnée en f2775b640044786b88fd5e865709722d8c0ccdb6 après contrôle des deux validations et des verrous. Validation main 49051196338 réussie. Atelier privé synchronisé en 5f28096e7ba850224e0dbf4af2d4ebb3bbb31397, VERSION relue. À 01 h 34 UTC le dernier cycle observé est manuel (48991534307), le déclenchement de 06 h 17 UTC reste à constater.

Branche de livraison suivante — sélection des relevés BD et manga par dates de ventes avant rendu, attente de clôture sans épuiser les reprises, collecte du lundi sur les sept jours achevés. Préparation sans réseau du transfert de chaque PNG final par identifiant Buffer et rapprochement avec une lecture Instagram distincte. 47 tests ciblés réussis. Épreuve locale sur neuf dossiers existants, 56 pages, réponses fictives uniquement. Aucun nouveau contenu revendiqué. Aucun envoi, aucun changement des workflows de diffusion.

Prochaine action — vérifier la pagination et les refus sur données simulées, puis le cycle schedule sur GitHub en comparant l’index privé à eabb3580c78057b7e077a13d8978165b43833963. Les classements restent décalés et le manga incertain. L’édition du 14 doit être rafraîchie lundi. Ni les permissions des API ni une publication réelle ne sont établies.

### Livraison groupée PR 40 — branche uniquement

Suite des commits cd71537 et 64c2b32. Le rapprochement traite les erreurs métier sous HTTP 200, refuse les reçus incohérents et ne propose aucune réémission. Contrat de transfert selon https://developers.buffer.com/guides/hosting-media.md — les seuls PNG finaux sont préparés en mémoire. Aucun secret, aucune URL des originaux et aucun transport. La lecture indépendante attend le compte Meta configuré, le permalien concordant, les heures, la légende et les enfants du carrousel. Ce contrôle ne compare pas les pixels recompressés par Instagram.

81 tests ciblés réussis. Rejeu hors ligne final sur 9 dossiers et 56 PNG existants avec réponses fictives, aucune publication. Projection de l’agenda sur mémoire restaurée au 14 décembre à 06 h 17 UTC — ACTUS puis MANGA. Recalcul local de la semaine du 30 novembre au 6 décembre avec les notices Dialogues réelles conservées, 15 des 16 incertitudes levées, sept titres inchangés. Le classement reste A_VERIFIER pour 9782266363709. La semaine du 7 au 13 n’est pas encore close. Le dépôt privé conserve son état et sa version PR 39.

Prochaine action — constater l’événement schedule du 13 et les changements de l’index. Ne synchroniser la PR 40 qu’après accord de fusion. Avant toute diffusion il restera à vérifier l’état du compte, les habilitations Buffer et Meta, le canal, les quotas et à qualifier le transport sous autorisation explicite. Maintenir le refus définitif du carrousel Doré.

## 13 décembre — reprise exclusive BD, manga et actualités, PR 40

Point de sauvegarde après interruption. Trois BDZoom relus (semaines finissant les 15, 22 et 29 novembre), 21 couvertures et 24 pages. Livres Hebdo propose trois rangs BD en accès public, la page complète renvoie 403. Aucun assemblage avec Edistat. Nouvelle sélection par date de disponibilité, archivage du tableau et recoupement des ISBN. Rejeu de quatre Top 200 ActuaLitté avec sept couvertures chacun, encore 1, 1, 22 et 1 classements de genre à préciser respectivement. Deux numéros illustrés des actualités (7 et 14 décembre) en préparation, 30 novembre incomplet. Les 66 tests ciblés du dernier lot sont passés. Aucune qualification globale.
Prochaine action — réutiliser les notices ISBN concordantes, compléter la recherche historique du 30 novembre et conserver un rejeu vérifiable de chaque édition. Aucun changement de main.

### Trois séries réelles enregistrées — PR 40 sans fusion

[Corpus et index des éditions dans l’atelier privé](https://github.com/georgesatinne-design/illyadera-atelier-prive/tree/b0a0265d63da080a0ce35ba97824cbe55eedd490). Branche isolée qualification/editions-2026-12-13, hors de la mémoire quotidienne. Arbre distant relu, dix dossiers, 64 illustrations et couvertures, 74 pages. L’index donne les dates, liens des articles, titres, visuels et chemins par édition.

- BDZoom, semaines terminées les 15, 22 et 29 novembre. Tableaux et couvertures des sept premiers rangs vérifiés. Dernier article le 9 décembre. Livres Hebdo, trois rangs publics seulement, accès au tableau complet refusé (403). La fenêtre d’interruption reste sans source gratuite complète de substitution. Ne pas compléter avec un autre panel.
- ActuaLitté, Top 200 général Edistat, ventes terminées les 15, 22, 29 novembre et 6 décembre. Vérification des sept positions et de leurs ISBN par série et zéro genre encore indéterminé avant le septième selon les notices collectées. Le catalogue Bédé.fr actuel ne confirme pas historiquement les trois premiers palmarès. Visuels d’archives signalés, sans prétention de classement spécialisé officiel. Le dernier Top 200 est paru le 11 décembre.
- Actualités des lundis 30 novembre, 7 et 14 décembre. Créneaux de sept jours, cinq sources datées et cinq illustrations par numéro. La dernière édition reste provisoire. Deux articles ont des documents cités concordants, sans preuve d’indépendance. La majorité des événements n’a pas encore deux confirmations.
- Rejeu hors ligne terminé sur les dix dossiers avec les pages web et visuels archivés. 77 tests ciblés réussis dont quatre contrôles sur le corpus privé. Le test négatif enlève délibérément une preuve de genre en mémoire et vérifie le refus. Le rejeu ne mesure pas la disponibilité future des sites.

Depuis le dépôt de code, ARCHIVE étant une extraction du commit privé et SORTIE un chemin neuf :

    python -m qualification_editions "$ARCHIVE" "$SORTIE"
    ILLYADERA_ARCHIVES_EDITIONS="$ARCHIVE" python -m unittest discover -s tests -p test_editions_reelles.py

Action suivante — comparer la collecte du lundi 14 à la préparation du dimanche et étendre les recoupements des événements. Conserver l’arrêt sur tout Top 7 incomplet. Aucune fusion ni diffusion.

## 13 décembre 2026 — après intégration de la PR 40

Objectif exclusif des trois rubriques, sans diffusion. Fusion 1d7c3ceb après synchronisation
67097b74 avec eb8fa848 (38 fichiers de sauvegarde identiques à main), 31 contrôles locaux
de sécurité réussis, validation PR 49104012097 puis validation main 49104184805 réussies.
L’atelier a été aligné à cette version par c7939115, seul atelier.yml a changé.
Le corpus privé des dix éditions reste intact à a89072d9. Le rejeu utilise son barème V3.

Le cycle automatique 49086553440 de 08 h 20 UTC a utilisé f2775b64 avant la fusion.
986 entrées restaurables avant, 1 013 après, 27 ajouts dont huit originaux, 18 changements,
aucune suppression. 17 pistes, zéro fait nouveau déclaré et aucune nouvelle page de carrousel.
Alerte de période BD et manga, genres manga incertains, revue des images et de la transparence.
Suspension locale conservée, aucun envoi observé.

Travaux groupés après la fusion, non déployés. Relecture de l’archive BD avec contrôle des
octets et des rangs. Le relevé du 23 au 29 novembre est conservé sans créer une nouvelle
édition pendant la pause. L’aperçu Livres Hebdo ne justifie pas sept rangs comparables.
Le 13, nouvelle collecte du Top 200 publié le 11 (30 novembre au 6 décembre), 50 exclusions
et sept mangas aux positions 4, 5, 22, 23, 44, 49 et 57, contrôle ISBN de la marque éditoriale,
sept couvertures réutilisées et huit pages régénérées avec mention de reconstitution.
La recherche Actus étendue et le barème V4 retiennent une remise de prix au lieu d’une
annonce de sortie. Cinq articles relus et six pages préparées dimanche pour le lundi.
Un document concordant ne vaut pas confirmation indépendante des cinq événements.
Les justificatifs de cet essai sont isolés dans l’atelier privé à acd59616.
Avec ILLYADERA_COLLECTES_13 et ILLYADERA_ARCHIVES_EDITIONS pointant respectivement
sur les extractions privées du 13 et du corpus initial, 45 contrôles réussis via
PYTHONPATH=tests python -m unittest test_collectes_hebdomadaires test_editions_reelles
test_actus_news_priority test_actus_search_memory test_actus_weekly_pipeline
test_actus_editorial_v2 test_livraison_autonome test_autonomie_transversale (une commande).
Le premier essai avait détecté le changement d’ordre historique des prix, corrigé en
explicitant la version du barème de rejeu.

Prochaine action le 14 décembre après le cycle programmé. Comparer les objets du nouvel
index à 88a797bf, vérifier collecte en heure de Paris, cinq sources, six empreintes et
version chargée. Ne jamais assimiler la préparation du dimanche à l’actualisation du lundi.
La nouvelle livraison reste soumise à autorisation de fusion et de synchronisation.

## Après PR 41 — branche illyadera/autonomie-hebdo
Base e9645b09 validée, atelier privé f6679921 inchangé. Cycle du 13 antérieur à cette version.
Suppression du palmarès mensuel, retrait de ses tâches, deuxième dimanche sans remplacement.
Les dossiers historiques restent dans le coffre et ne sont plus réactivés à la restauration.
Premier passage de 658 tests dont sept ignorés et une attente obsolète du dimanche.
Test hebdomadaire corrigé et rejoué avec succès sur six jours actifs et aucune réservation le septième.
Prochaine étape : qualification des sources, coordination des recherches et contrôle des dossiers restaurés.
Conserver les observations naturelles des 14, 15 et 16, aucune diffusion.

### Contrôles en copie isolée le 13 décembre
- Comics, MDCU/BDFugue semaine 50, article 42634. Premier rendu bloqué à quatre
  couvertures. Le serveur a livré le WebP du rang 4 sans type MIME. Décodage
  borné, cinq couvertures, six pages puis relecture du classement réussie.
  Perte de la Story simulée, régénération depuis le parent réel à empreinte identique.
- Edistat, semaine 49 du 30 novembre au 6 décembre. L’ordre des 200 ISBN correspond
  à ActuaLitté. Sept égalités de rang, la première au rang 62. Vérification des sept
  mangas et sélection séparée BD hors mangas aux positions 3, 6, 7, 10, 16, 19, 27.
  Essai réel du producteur BD, sept couvertures et huit pages relues. Ce palmarès
  reconstitué ne remplace ni les données GfK ni leur date dans les archives.
- Contrôles locaux des pièces Actus, manga et comics réussis. Une citation DC concorde
  sur six termes. La page Bananas ne suffit pas à confirmer le prix séparément.
  Aucun de ces essais ne prouve une exécution planifiée de cette branche.
Prochaine action : vérifier les reprises par module et la planification sur l’ensemble de la suite.

### 13 décembre 2026 — qualification groupée, branche autonomie-hebdo
- 02be94b et 00f1503 sauvegardés. Suite locale avec archives privées réussie
  (658 tests). Dernier contrôle ciblé de six modules réussi (52 tests).
- Producteur manga relancé en atelier local isolé sur la même édition du 30/11 au
  06/12. 200 ISBN recoupés, sept couvertures réutilisées, zéro genre incertain,
  huit pages. Edistat et ActuaLitté décrivent le même panel.
- Nouvelle collecte du dimanche pour le 14/12. Trois URL communes à la précédente
  préparation, deux différentes. Six pages et cinq illustrations. Articles relus
  sur Angoulême, Kemono Incidents, Bananas, Crazy Quilt et l'exposition Lucky Luke.
  Les deux flux complémentaires ont fourni 22 titres datés et aucune concordance
  supplémentaire. Recherche par paire de noms sans résultat exploitable, aucun
  nouveau récit corroboré. Une erreur de recherche ne prouve pas l'absence de source.
- Les quatre dossiers passent la relecture locale. Transparence à vérifier pour
  tous, proximité visuelle à examiner pour les comics, Actualités à rafraîchir le
  lundi. Aucun transport. Le rejeu privé utilise ILLYADERA_ESSAI_HEBDO pointant sur
  la racine isolée et tests/test_livraison_hebdo.py. Médias non versés au dépôt public.
- Suite attendue sur la version 41 inchangée, comparer les résultats naturels
  des 14, 15 et 16 aux justificatifs précédents. Ne pas confondre les préparations
  locales avec une exécution GitHub ou une conservation distante de ces résultats.
- PR 42, contrôle complémentaire du coffre dans un espace privé temporaire.
  1 832 fichiers sauvegardés puis restaurés dans une extraction vide, dont de
  nombreuses archives. Les 28 pages des quatre éditions et leurs justificatifs
  passent la relecture depuis cette extraction. Ce nombre ne mesure pas la nouveauté.
  Le diagnostic BDFugue lit désormais cinq titres en une passe et signale que la
  fenêtre glissante de 30 jours ne prouve aucune vente hebdomadaire.

### 13 décembre 2026 — clarification du deuxième dimanche, PR 42
Le deuxième dimanche est un jour libre ordinaire. Une anecdote reste soumise aux
contrôles habituels. Un dossier d’une autre rubrique déjà présent empêche son
remplacement. Aucun déplacement, aucune programmation. 63 contrôles locaux réussis.
Rejeu BD hors réseau du 30/11 au 06/12 avec mention de reconstitution dès la
première ligne. Comparaison des données, légendes et bandeaux des huit pages avec
les huit pages GfK du 23 au 29/11 réussie. Atelier privé toujours sur e9645b0.
Prochaine étape après validation GitHub, attendre l’accord de fusion.

### 13 décembre 2026 — après intégration de la PR 42
- Fusion 72248ad validée par l’exécution 49117865777. Atelier privé daed05b épinglé
  sur 72248ad, index d37863a inchangé. La branche de qualification reprend aussi
  4d17cec (sauvegarde photo). Ne pas la déployer. Préserver les contrôles du 14 au 16.
- Audit P0. Verrou réel déjà présent. Suppression automatique, requête Graph et
  confirmation fictive indépendante retirées. Les droits non validés bloquent le prévol.
  Gestionnaire hors ligne, réservation avant tentative et refus sur compteur illisible.
  Essai concurrent dans qualification/quota-simulation privée, une écriture acceptée
  et une refusée en 409. Pas d’accès au compte Buffer. Le compteur réel est inconnu.
- python -m autonomie.qualification_quota reproduit docs/simulation_quota.jsonl.
  Hypothèses pour chaque créneau, lecture de file, un transfert par page, création,
  deux rapprochements. Deux contrôles du Reel. Pagination un jour sur dix et
  marketing hebdomadaire. 458 requêtes en 30 jours, 1368 en 90, maximum glissant
  466, sur un canal fictif. Avec 550 consommations externes, 32 opérations différées.
  Limites vérifiées sur https://developers.buffer.com/guides/api-limits.html.
  Aucune extrapolation au solde du compte. Prévoir vérification manuelle et
  initialisation contrôlée avant tout futur transport. Jamais de reprise à date fixe.
- Suite locale intermédiaire de 671 tests, neuf ignorés, aucune erreur. Suite
  ciblée après intégration des simulations natives, 45 réussis. Prochaine action
  technique, qualifier les images des découvertes et contrôler le rendu du Reel.
