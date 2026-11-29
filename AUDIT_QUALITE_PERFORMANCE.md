# Audit qualité et performance — 29 novembre 2026
Base da0a904. Contrôle des chaînes de publication BD, Manga, Comics, anecdotes, actualités et stories.
- Réutilisation de la règle de dates Manga en collecte ET en contrôle de diffusion : le samedi après le vendredi attesté est accepté dans les mêmes conditions.
- Audit des couvertures relié au rang ET à l'EAN pour Manga ; rangs distincts et méthode de classement cohérente pour Comics.
- Validation mutualisée des fichiers PNG livrés : décodage intégral, contrôle d'intégrité, dimensions, liste sans doublon, noms confinés au dossier. Les images distantes restent soumises aux contrôles existants ; la validation locale ne prouve pas l'identité du média reçu par Buffer.
- Polices mises en cache, fond graphique décodé et redimensionné une fois par version de fichier, copie indépendante par page. Aucune modification des graphismes ni du calendrier.
- Tests hors production pour incohérence de dates, mauvais rang de couverture, méthode contradictoire, PNG tronqué, chemin sortant, isolation du cache graphique.
- Les anciens modules Manga V1–V7 sont encore appelés par l'audit du lundi : ils ne sont pas supprimés. Leurs sorties ne sont pas assimilées à la production moderne.
- Le gain de temps réel n'est pas encore mesuré. Les changements de workflows de publication seront isolés pour éviter un déclenchement massif sur main.
