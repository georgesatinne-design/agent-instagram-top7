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
