# Mission 48 — atelier autonome sans diffusion

**Décision proposée le 23 décembre 2026 — maintenir la diffusion fermée.** Un renouvellement réel a été observé hors production. Le seuil de dix et le rythme durable de sept parents et sept Stories par semaine restent à démontrer. La branche de départ est main à la révision 9795b62. Aucune donnée du coffre, aucun rendu privé ni journal brut ne fait partie de cette PR.

## Cartographie et arbitrages

Exécuter `python -m autonomie.cartographie` dans le dépôt pour obtenir les imports module par module, les commandes, les cron, les capacités d’écriture et les corps identiques. Analyse statique de 279 fichiers Python, tests inclus, 15 workflows et un modèle. Elle exclut les imports calculés, les corps de moins de cinq lignes du rapprochement et les branches exécutées conditionnellement de toute conclusion sur le trafic réel. Les trois dépendances du cycle sont Requests, Beautiful Soup et Pillow. Piper, faster-whisper et NumPy apparaissent dans le code historique hors du chemin planifié. Aucune dépendance installée supplémentaire.

| Ensemble | Rôle et décision |
|---|---|
| anecdotes_bd_phototheque | Ancien pilote public lancé en doublon. Le job du 23 décembre a duré 75 s et le dernier commit de main est une mise à jour de photothèque. Retrait du cron, du push, de l'exécution et des droits d'écriture. Fichier inerte conservé pour la traçabilité. |
| actus_9e_art, anecdotes_bd_auto, comics_top7_auto, hebdomadaire, manga_top7_collecte, stories_illyadera, reels_illyadera, marketing_illyadera, audit_buffer_lecture_seule | Jobs déjà bloqués par condition fausse. Aucun réveil de ces chaînes. Le générateur vidéo inaccessible a été retiré du chemin anecdote. |
| exemple_anecdote_9_decembre, renouvellement_anecdotes | Manuels bloqués. La paire identique matching/match de migration et renouvellement vérifie des reçus historiques. La conserver évite de toucher au transport. |
| validation, audit_manga_sources, diagnostic_sources_classements | CI, diagnostic Manga et diagnostic manuel en lecture. Ils ne pilotent pas l’atelier. |
| atelier.yml.in | Seul modèle privé de production. Vérification du dépôt et de la branche, révision épinglée, travail isolé, sauvegarde puis surveillance en lecture seule. |

La chaîne est calendrier_editorial → orchestrateur → reprise_privee → validation → pilote en mode réserve → livraison locale et suivi → coffre. Les validations des sources, les gabarits et le calcul des empreintes restent dans les agents spécialisés.

| Agent | Source, contrôle et blocage |
|---|---|
| Manga | Relevé daté, classement et couvertures par ISBN, preuves de rayon et concordance. Garder la référence vérifiée antérieure. Refuser les genres ambigus. |
| BD | Édition datée et preuve de période. L’archive hors semaine ne remplace jamais le Top attendu. |
| Comics | Conserver la période hebdomadaire documentée et l’édition précédente. Exclure les fenêtres glissantes et l’ancien mensuel du planning. |
| Actus | Cinq articles récents distincts puis recherche des images sélectionnées, six pages. Les droits absents imposent une revue. |
| Anecdotes | Priorité aux notices avec corpus visuel. La file documentaire précède les photos même si la banque était vide. Le repli Web général ne complète que la dernière scène et partage le compteur de recherches. Les preuves partielles restent réutilisables. |
| Stories | Le parent produit la Story. Vérifier la première page et le SHA-256 de la Story. Réparer uniquement à empreinte identique. |
| Supervision | Relecture locale, reçus, doublons, droits, marges et refus conservés. Une phase terminée peut contenir un dossier en attente. L’état de chaque créneau reste dans suivi.json. |

## Temps, interruptions et stockage

Deux réveils à 01 h 17 et 09 h 17 à Paris, veille à 15 h 47. Le 23 décembre, le job privé a commencé à 12 h 26 min 49 s à Paris, plus de sept heures après le premier horaire précédent. À retard identique, la première fenêtre proposée aboutirait vers 08 h 27. Le second réveil peut remplacer un premier absent. Le moteur prend la fenêtre réelle la plus récente, sans rejouer les anciennes éditions. Les délais de sécurité de six heures restent appliqués même si deux réveils se rapprochent. GitHub peut retarder ou supprimer les deux déclenchements et la veille elle-même.

Une clé de fenêtre locale enregistrée en UTC dans orchestration.json évite les doubles lancements. Une extraction interrompue relit l’intégrité avant de reprendre les phases inachevées. Les actions et les images ont leurs propres points de reprise. Le verrou Actions sérialise les écritures. En cas de disparition du runner avant sauvegarde, seule la dernière révision enregistrée est récupérable. Le journal relève durée, CPU, RSS maximal Linux et tentatives HTTP de Requests par phase, sans URL ni contenu. Les requêtes des sous-processus éventuels ne sont pas incluses.

Le clone initial vérifie l’arbre Git. Le manifeste complet index.json reste la référence. Le sous-ensemble actif.json garde les métadonnées, les originaux référencés par les JSON et les médias courants. Les originaux non référencés et médias de dossiers de plus de quinze jours restent archivés. Au cycle suivant le clone filtré extrait seulement les objets actifs. Chaque objet extrait est vérifié avant écriture. Les objets froids sont vérifiés lors de la restauration complète. Le stockage historique continue de croître.

## Mesures réelles hors production

Copies temporaires privées sans identifiants sociaux, aucune écriture distante. Le dernier coffre comptait 2 107 chemins, 2 072 objets référencés et 305 118 803 octets uniques. La version précédente comptait 1 983 chemins et 288 830 209 octets, soit une croissance de 16 288 594 octets. L’extraction courante a utilisé 1 562 chemins, 1 527 objets et 231 624 295 octets, soit 24,1 % d’octets en moins. Test de clone filtré sur une réplique Git locale. Après sauvegarde partielle, égalité intégrale des associations chemin/empreinte et restauration des 2 107 fichiers. Durées locales indicatives de 1,014 s en intégral et 0,850 s en partiel, hors transfert réseau.

Pour éviter de refaire une prospection à moins de six heures du dernier cycle, le test complet a démarré sur la sauvegarde précédente sans modifier son horloge ni ses compteurs. Exécution de preparation_privee CYCLE avec les collecteurs et moteurs réels, puis relance dans la même fenêtre. Résultats mesurés sur la copie uniquement.

- Deux anecdotes et leurs Stories préparées sur trois parents tentés. La BD attend une période valide. Les alertes Manga et Story en retard restent visibles.
- Deux packs libres au départ. Cinq rendus réussis sur huit tentatives photographiques, trois indisponibles. Après affectations et contrôle des licences, quatre packs libres et un en revue droits. Le stock distant n’a pas changé.
- Un nouveau fait recoupé, trois images et cinq pages conservées. Les [notices BnF](https://catalogue.bnf.fr/ark:/12148/cb43900112q) et [Met](https://www.metmuseum.org/art/collection/search/57804) établissent quinze volumes jusqu’en 1878, après le décès de Hokusai en 1849. Relecture des deux sources archivées identique au fait enregistré. Le Met documente la prolongation de la série. La création reste sous contrôle de transparence.
- La règle de recoupement Hokusai est spécifique et ne peut fournir ce fait qu’une fois. Les index tournants Wikidata, [Media Arts Database](https://mediaarts-db.artmuseums.go.jp/sparql) et [Grand Comics Database](https://www.comics.org/api/series/1/?format=json) orientent les recherches. Les deux nouveaux connecteurs ont renvoyé des notices réelles. GCD fournit uniquement des pistes bibliographiques. Aucune licence d’image déduite des métadonnées. Le rendement continu de ces recherches reste inconnu.
- 63,10 s de temps écoulé, 25,33 s CPU, 322 868 Kio de RSS maximal, 73 requêtes dont deux erreurs HTTP. Relance en 0,09 s avec zéro requête. La sauvegarde d’essai contient 2 155 chemins, aucun ancien chemin perdu, 325 432 198 octets uniques, dont 36 793 113 nouvellement référencés.
- Sur les 13 dossiers historiques contrôlés, 13 liens parent/Story et leurs empreintes sont intacts. Douze éditions relues, l’ancien Comics mensuel reste incompatible. Manga du 30 novembre au 6 décembre conforme, Comics des 7–13 et 14–20 décembre conformes. La BD du 23–29 novembre porte un décalage. Aucun de ces résultats ne prouve sept éditions fraîches chaque semaine.

Le job privé observé a duré 83 secondes, soit deux minutes si arrondi par job Linux. Le retrait du job public ne crée pas de crédit privé. Aucun service ajouté. Mêmes trois déclenchements et mêmes plafonds de 26 + 26 + 3 minutes, soit 1 705 minutes au maximum sur 31 jours hors relances. Le montant facturé et le solde de minutes ne sont pas connus. Le taux de croissance ne peut pas être extrapolé à partir d’un seul intervalle.

## Validation indépendante, migration et retour

1. Avant activation, vérifier la CI, exécuter `python -m unittest discover -s tests -p 'test_mission4*.py'` et comparer les résultats réels aux indicateurs ci-dessus. Les injections de panne, de doublon, d’interruption, de retard et les quatre semaines simulées testent les mécanismes seulement.
2. Sur copie 0700 hors Git, sans jetons ni transport, conserver la révision privée de départ et une sauvegarde intégrale immuable. Tester coffre.restaure, sauvegarde avec operationnel=True, nouvelle restauration partielle puis intégrale. Comparer les empreintes, les refus et les reçus. Contrôler le quota disponible.
3. Seulement après accord indépendant, intégrer la PR, vérifier l’arrêt public et épingler le SHA approuvé dans le modèle privé. Remplacer le workflow existant sans ajouter un second ordonnanceur. Ne fournir aucun secret de diffusion. Attendre la fin de toute écriture avant bascule.
4. Suivre sur quatre semaines réelles les échéances, renouvellements nets, droits, délais et volumes. Exiger sept parents, sept Stories par semaine et dix packs libres maintenus avant toute conclusion sur l’autonomie. La diffusion reste une décision séparée.
5. Pour revenir en arrière, suspendre les réveils privés, sauvegarder la dernière révision et restaurer intégralement depuis index.json. Vérifier toutes les empreintes. L’ancien synchroniseur refuse actif.json à la racine. Conserver cet index dans la copie immuable et retirer uniquement l’index dérivé dans la révision de retour après validation. Garder index.json, objets, reçus et journaux récents. Réépingler la version précédente et son modèle privé. Laisser la photothèque publique et les transports désactivés.
