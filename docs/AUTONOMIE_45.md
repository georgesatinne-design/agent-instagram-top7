# Autonomie éditoriale — mission 45

Base examinée à partir de main (4c8edc2), après fusion de la PR 43. Le modèle privé reste inactif dans ce dépôt. Aucun changement de charte, de reçu ou d’archive. Aucun accès social requis.

## Du calendrier au coffre

Le cycle unique pouvait échouer après avoir consommé ses deux dossiers sans laisser six heures pour réessayer. Le modèle `autonomie/atelier.yml.in` prévoit désormais deux passages à 05 h 17 et 14 h 17, heure de Paris, espacés de neuf heures. Un seul atelier écrit à la fois. Chaque passage traite jusqu’à trois dossiers, le parent et sa Story ensemble. Le calendrier conserve chaque semaine les Actus du lundi, le Manga du mardi, les Comics du jeudi, la BD du vendredi et trois anecdotes. Les sept Stories suivent leurs parents. Les Réels sont désactivés même si une variable héritée demande leur activation. Les preuves vidéo historiques restent contrôlables.

- Le premier passage journalisé de la journée exécute la prospection. Le second réserve son temps aux dossiers. La prospection dispose de 450 secondes et 28 unités de travail. Une unité peut entraîner plusieurs requêtes. Le compteur de recherche d’images est partagé dans le cycle avec un plafond de 28. Les limites propres aux collecteurs restent applicables.
- La validation dispose de 540 secondes par passage. Les échecs de collecte laissent passer la validation. Le délai de six heures entre tentatives ordinaires est conservé avec deux possibilités le jour prévu si les tentatives anticipées ont échoué. Les Actus sont revérifiées le jour prévu. Un classement glissant ou à confirmer est signalé, une vérification échouée ne valide pas l’ancien dossier dans le suivi. Aucune reprise ne vaut autorisation de diffusion.
- La réserve vise dix packs libres, en anticipant les affectations à venir et les expirations. Elle écarte les sujets refusés, affectés, utilisés ou redondants et vérifie le recoupement des faits. Les packs restaurés passent les contrôles d’illustrations, de licence et d’empreintes. Le seuil donne lieu à une alerte si les sources ou les droits ne permettent pas de l’atteindre.
- Le coffre vérifie les objets SHA-256 et les chemins avant restauration ou sauvegarde. La reprise courante réexamine les dossiers depuis J−2, y compris les dossiers futurs. La reprise explicite reste complète. La sauvegarde reste tentée après échec de production. Une annulation forcée peut perdre le travail depuis la dernière sauvegarde.
- Le journal privé `sorties/validation/cycles.json` conserve les passages et la réserve. Chaque date possède un `suivi.json` avec échéance, états successifs et empreintes par créneau. Les avertissements Actions couvrent échec, échéance à six heures ou moins et retard. À 15 h 47, un contrôle en lecture seule vérifie le journal sauvegardé et échoue si un passage terminé manque dans sa fenêtre de démarrage de 75 minutes. Une panne générale d’Actions peut aussi empêcher cette alerte.

## Preuves et limites

`python -m unittest discover -s tests -p test_mission45.py` reproduit le test hors réseau, sans identifiants. Du 15 mars au 11 avril 2027, 56 passages dans un même atelier traversent le passage UTC+1 vers UTC+2. Le test vérifie 28 parents et 28 Stories distinctes avant échéance, 12 anecdotes différentes, 13 packs initiaux puis au moins 10 libres chaque soir. Il injecte une panne Actus, une interruption le 24 mars avec sauvegarde et restauration, puis des Comics tardifs le 1er avril. Le contrôle des absences couvre aussi le 31 octobre.

Le calendrier, les tentatives, le stockage des packs, les empreintes, le coffre et le suivi sont exécutés. Les faits, sources, rendus et incidents sont simulés, avec sélection éditoriale contrôlée. Ce test ne mesure ni la disponibilité des éditeurs ni le débit réel de création de faits fiables.

Sur une copie isolée des [dossiers de la mission 44](STABILISATION_44.md) du 21 au 27 décembre 2026, le chemin du dossier BD a été rétabli selon l’arborescence de production. Le coffre a restauré 680 fichiers issus de 674 objets. La supervision a retrouvé sept Stories et six dossiers contrôlés (Manga et BD de huit pages chacun, Comics de six pages et trois anecdotes de cinq pages). Les Actus de six pages restent en revue pour les droits des illustrations. Après affectation, cette copie publique ne fournit qu’un pack libre sur dix attendus. Les données privées et les collectes en direct n’ont pas été contrôlées. La tenue permanente du seuil réel reste à démontrer.

## Consommation et décision

Pour 31 jours, les enveloppes de prospection et validation représentent 790,5 minutes hors installation, contrôle et sauvegarde. Les plafonds des jobs Linux donnent 31 × (2 × 26 + 3) = 1 705 minutes, ou 1 650 pour 30 jours, hors relances manuelles, CI et autres workflows. Sur un forfait de 2 000 minutes partagées, il resterait au moins 295 minutes pour le reste sur 31 jours si les seuls jobs décomptés étaient ceux du modèle. Le solde réel et la croissance du coffre sont inconnus.

Avant toute activation après validation, contrôler le solde Actions, la durée de restauration et les dix packs privés libres, puis épingler la révision validée dans le modèle privé. Aucun déploiement effectué. Une pénurie ou une source tardive doit rester visible même si elle empêche de remplir un créneau.
