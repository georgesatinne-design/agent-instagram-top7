# Reprise intégrale Illyadera — registre de refonte
Date : 7 décembre 2026. **État : audit initial partiel, pas une validation finale.**
Périmètre exclusif : georgesatinne-design/agent-instagram-top7. Base immuable : 9ae8e610cecb55989fc73876b5ae1a012fd22e77.
Aucun déploiement, aucune mutation Buffer, aucune suppression de médias, aucun autre dépôt. Ce registre est un document de travail unique, destiné à être mis à jour plutôt qu'à multiplier les nouveaux audits.

## Mandat
Conserver les objectifs des ajustements passés, non leurs implémentations. Remplacer des composants cohérents par une version complète, simple et testable, sans empilement de correctifs ni réintroduction de fonctionnalités écartées. Ne pas effacer l'historique, les preuves, les reçus, les médias référencés, les tests de comportement ni les chartes. Les branches anciennes servent de sources d'exigences, pas de lots à fusionner aveuglément. Ne fusionner ni activer la production sans validation. Aucun service supplémentaire payant.

## Inventaire constaté
- Arbre complet (non tronqué) : 1 095 fichiers, 113 fichiers Python hors tests, 100 fichiers sous tests, 14 workflows dans main, 31 branches au moment du relevé. 28 PR historiques dont 3 ouvertes, toutes en brouillon. 459 fichiers sous public_media, 329 513 864 octets.
- 37 groupes de blobs Git strictement identiques, 54 chemins redondants au-delà d'un exemplaire par groupe. Les séries public_media/44807466627/BD et public_media/44851457451/BD contiennent par exemple des PNG identiques. Une URL peut néanmoins être référencée indépendamment ; inventaire uniquement, aucune purge.
- Documents examinés : README, STRATEGIE_AGENT, POLITIQUE_COUT_ZERO, STRATEGIE_COLLECTE, MISE_EN_SERVICE, AUDIT_TECHNIQUE, AUDIT_INCIDENTS, AUDIT_AUTONOMIE_ANECDOTES, AUDIT_STOCK_ARCHIVES, AUDIT_SIMPLIFICATION_MANGA, AUDIT_COHERENCE_V4, calendrier_publication.json et calendrier_editorial.py, validation.yml, portions de la recherche d'images et tests associés. Métadonnées des 28 PR, comparaisons des 5 branches inachevées, 50 commits récents et journaux ciblés. Ceci ne signifie pas que les 1 095 fichiers, toutes les versions, tous les commentaires ou tous les commits ont été lus intégralement.

## Contrats fonctionnels à conserver
| Domaine | Contrat à reprendre dans les tests de comportement |
|---|---|
| Calendrier | Paris : BD vendredi 17h, Manga mardi 18h, Comics hebdo jeudi 18h, Comics mensuel deuxième dimanche du mois suivant 18h, Actus lundi 18h, Réel mercredi 18h, story quotidienne 20h ; anecdotes 18h et vendredi 17h sur créneaux libres provisoires. Marges de 45 min Tops et 30 min anecdotes ; ne pas déplacer silencieusement une édition arbitrée ni reporter le mensuel au troisième dimanche. Collecte et publication distinctes. |
| BD | BDZoom ; 7 titres distincts, rangs et période exacts, couvertures contrôlées, traitement des tirets Unicode, pas de données de démonstration publiables. |
| Manga | ActuaLitté/Edistat Top 200 et recoupement Bédé.fr, semaine explicite, identité ISBN/édition exacte, couverture 7/7, seuils documentés sans abaissement, rangs généraux internes uniquement, les corrections sur un post futur se font sur le même ID. Préserver le diagnostic historique tant que ses fonctions et tests sont utilisés. |
| Comics | Top 5 hebdo et Top 7 mensuel distincts, MDCU/BDFugue, portée de l'enseigne et fenêtre réelle, secours du jeudi borné, jamais combler des rangs absents. |
| Anecdotes | Faits authentiques, originaux, recoupement indépendant, pas de rumeurs ni de texte commercial trivial ; 5 pages avec au moins 3 scènes pertinentes et distinctes, pas d'images générées. Droits explicites et attribution lorsque requise. Découverte structurée et directe, preuves durables, réserve cible 30 faits inutilisés et 10 jeux de médias prêts, horizon 14 jours, 4 plans/run. Pas de doublons narratifs, ni de stock fictif. |
| Actualités | Cinq sujets récents, distincts et attribués, une couverture + cinq pages 1080x1350, abstention si insuffisant, remplacement en place de l'anecdote provisoire seulement lorsque prêt. Règles d'images à harmoniser : les droits non renseignés ne sont pas une licence. Les documents historiques et le code divergent sur les images tierces. |
| Stories | Visuel entier du contenu réellement prévu/publié le jour même ; sans texte ajouté ni recadrage ; 1080x1920, zone sûre 920x1520, story autonome. Ne jamais supprimer une publication principale pour en créer une. |
| Réels | Mercredi, conversion en place sur ID de l'anecdote du sujet, sans création supplémentaire ; vidéo 1080x1920, H.264/AAC, voix française locale, sous-titres alignés, archives authentiques, contrôle du MP4 encodé. Préserver le carrousel en cas d'échec. Ne pas confondre réalisation artistique validée avec une empreinte de fichier. Relire le manuel des 160 sections et tous les retours du laboratoire avant de remplacer le moteur. |
| Marketing | Lecture seule, échantillons comparables et âge des posts, métriques manquantes non assimilées à zéro ; CTA prospectifs, pas de prétention causale, pas d'achat de trafic ni de statistiques privées de concurrents ; pas d'export public des métriques brutes. |
| Livraison | Maximum 10 posts Buffer Free, préserver les manuels ; réservations durables avant mutation, lecture complète, pas de renvoi après réponse ambiguë, priorité des Tops vérifiés, capacité contrôlée, réconciliation sans mutation, reçus distincts des preuves de diffusion. |
| Infrastructure | Coût additionnel 0 €, secrets exclusivement en configuration, protection main, validation PR sans secrets, accès réseau bornés, aucun contournement de blocage. |

## Incidents réels prioritaires
| Preuve | Diagnostic et critère de résolution |
|---|---|
| actions/runs/47833247658 | Manga 199/200. Le journal de la branche réparation identifie le titre « Je », ISBN 9782073099945. Tester titre court légitime, 200 ISBN uniques et conflit d'identité ; ne pas diminuer le seuil. |
| actions/runs/47846296261 et 47786908803 | test_sources_independantes_et_filtre_cc0 : 2 résultats au lieu de 1. Le filtre de découverte Commons accepte la sous-chaîne CC BY même sans crédit/licence/URL. L'étape de téléchargement comporte un autre filtre. La branche réparation contient déjà une solution ciblée et un test CC BY avec preuve complète. Reprendre le contrat dans un seul moteur de décision de droits, sans banaliser le domaine public ni changer les règles de pertinence. Les erreurs de rapport en aval peuvent être secondaires. |
| actions/runs/47858149235 | HTTP 429 Buffer. Retry-After 1 137 775 s observé le 7/12 ; le journal de réparation du 6/12 indique une échéance théorique autour du 20/12 à 20:49 Paris. Aucune garantie de retour du service à cette date. Stopper les appels redondants, respecter le délai serveur, préserver la préparation hors API. |
| actions/runs/47866348288 | Actus hors fenêtre du lundi. Vérifier distinction entre absence légitime, report, refus et incident ; ne pas transformer une abstention en publication réussie. |
| actions/runs/47829532053 | Étape de réconciliation en lecture seule en échec, cause exacte non établie par le journal filtré. Ne jamais déduire une diffusion d'un reçu ou d'un workflow vert. |
| actions/runs/47823567545 et docs/INCIDENT_PRODUCTION_20261206.md sur branche réparation | Sonde de réparation verte ; rapport antérieur 47801242938 documente 522 tests et les trois Tops hebdomadaires complets, Manga 76,36/100, 104 genres indéterminés. Résultats de l'ancienne branche, pas de la présente refonte ; pas de diffusion validée. Mensuel incomplet, réserve 2/10 à cette date. |

## Travaux parallèles à réconcilier
Comparaisons à main au relevé, valeurs ahead/behind :
- PR 26 illyadera/vnext-fiabilite : 41/124. Diagnostic des classements, stock, supervision, Actus. Conflits potentiels avec main et PR 27.
- PR 27 illyadera/consolidation-agents-20261201 : 2/24. Licences, abstention Actus, calendrier et migration. Lire les exigences et vérifier ce qui est déjà repris ailleurs.
- PR 28 illyadera/reels-manuel-integral-20261201 : 93/24. Nouveau moteur, manuel 160 sections, suppression de nombreux tests/anciens modules. Ne pas reprendre les suppressions sans couverture équivalente des exigences historiques et validation du rendu réel.
- illyadera/reels-refonte-pilote : 14/26. Plusieurs moteurs expérimentaux et workflows de laboratoire. Réutiliser les exigences validées, pas la multiplication des pilotes.
- illyadera/reparation-production-20261205 : 8/2, sans PR ouverte au relevé. Centralisation des appels Buffer et des actions composites, correction des incidents, sondes et tests. Point de départ technique à étudier en priorité, mais pas de fusion aveugle : Réels forcés à false dans central_schedule.py, date initiale de blocage codée en dur, persistance du budget via cache non garantie, ancien moteur toujours présent, mensuel et réserve incomplets. Ne pas réactiver les anciens déclencheurs en parallèle.

## Architecture cible proposée (à confirmer par inventaire complet)
1. Une configuration canonique versionnée pour calendrier, coûts, politiques de qualité et droits, avec migration des anciennes clés. Exemple de divergence confirmée : calendrier_publication.json contient encore MANGA et COMICS inactifs dans publications, alors que calendrier_editorial.regles les active de fait. Conserver les compatibilités nécessaires jusqu'à migration vérifiée.
2. Un modèle de contenu et de preuve commun ; adaptateurs de sources spécialisés. Mutualiser transport, budgets, identité ISBN, normalisation et diagnostic sans confondre les périmètres BD/Manga/Comics.
3. Une politique de médias et de droits, vérifications de contenu, pertinence et intégrité, stockage immuable référencé par empreinte. Les règles propres aux formats restent explicites. Rendu commun des briques graphiques, chartes originales préservées.
4. Un moteur de production par format, entrées/sorties explicites : collecte -> qualification -> rendu -> prêt à publier, indépendant de Buffer.
5. Un seul orchestrateur de publication et un seul client Buffer. Garde-fous locaux, journal d'intention durable, contrôle frais avant mutation, confirmation et réconciliation, persistance en cas de perte de réponse. Pas de duplication des opérations dans les workflows.
6. Supervision et marketing en lecture seule, statut commun : prêt, programmé, diffusé, abstention justifiée, en attente, incident. Ne jamais masquer une anomalie avec un état vert.
7. Réels : auteur/monteur unique, critères narratifs et artistiques vérifiés sur sortie audiovisuelle réelle, reprise des instructions historiques. Aucun moteur de production doublonné.

## Conditions de clôture
- [ ] Lecture intégrale des sources, configurations, documents, historique pertinent, PR et discussions ; matrice de traçabilité exigence -> code -> test -> résultat. Examiner les usages des modules historiques avant suppression.
- [ ] Reprendre chaque composant en version propre, isolée, sans modifier main ; un mécanisme canonique par responsabilité. Tester les cas de panne, permissions, délais, doublons, quotas et erreurs d'identité.
- [ ] Suite complète hors production verte ; tests historiques préservés ou remplacés par des preuves équivalentes. Tester réellement les workflows, pas seulement les fonctions.
- [ ] Générer tous les formats sur des données actuelles admissibles ; vérifier sources, couvertures, cinq actus, dix jeux d'anecdotes réellement utilisables, vidéo et audio, critères de marketing. Les données externes manquantes restent un blocage explicite.
- [ ] Vérifier la file Buffer et les diffusions en lecture seule lorsque l'API est disponible, protéger les manuels et les URLs actives. Aucun lancement aveugle des anciens runs.
- [ ] Déployer seulement après validation et autorisation, avec retour arrière, sans frais ni changement involontaire de calendrier. Vérifier les premières diffusions et la supervision.
- [ ] Nettoyer branches et chemins redondants seulement après preuve de non-usage et conservation des références. Ne pas réécrire Git.

## Limites du relevé
L'accès au dépôt par le connecteur GitHub fonctionne. Le clone dans le terminal a échoué (DNS github.com) et une collecte parallèle de workflows a subi une déconnexion du serveur. Aucun test local complet ni accès Buffer direct n'a été exécuté pour cette refonte. Les corrections de la branche du 5 décembre sont des candidats à consolider et non des résultats de la présente branche. L'audit initial reste ouvert ; aucune modification de code fonctionnel n'est déclarée terminée.

## Lot 1 — consolidation de collecte et médias (7 décembre)
Reprise des versions complètes des huit fichiers issus de la branche réparation du 5 décembre, pour la collecte Manga (titre court, ISBN formaté ou structuré, conflits), l'audit borné des genres, l'identité des couvertures, les recherches injectables et les licences Commons avec attribution prouvée, la rotation et le déficit du stock. Ajout des tests de régression correspondants, sans les tests Buffer dont le transport n'est pas encore consolidé. Les versions ont été comparées à main ; le résultat de la CI de cette nouvelle combinaison reste à obtenir. Aucun changement de workflow, de secret, de calendrier, de média ni de publication ; la centralisation et les Réels ne sont pas déclarés terminés. Le terminal ne peut pas résoudre github.com (git ls-remote échoue).
