# Homelessness_Clustering_Comparisons
This project is for the researching, implementation, and comparison of several different clustering algorithms and approaches all based in Google Colab. This specific project is done in collaboration with the Data Science Unit at ASU, with the purpose of clustering groups of homeless into various groups, based on how much they utilize various Maricopa County public services. To sum our results we find that there are five optimal clusters for homeless persons ranging from "Very Low Service Usage" to "Very High Service Usage'. Additionally we find that there exists substantial inequality between the highest and lowest users of said services, implying potential waste or inadequate solicitation of services. We conclude that more research is neccesary to gain insight into potential demographic differences in clusters.

# For Visualizations go to (scroll past summary): 
https://github.com/noahruiz416/Homelessness_Clustering_Comparisons/blob/master/HomelessAnalysis.md

## Resource Guide:
Within this readme you will find various links, which lead to different files in this repository. 

### Dependencies: 
Tools needed to get this project working on your machine
- Python 3.9+
- Numpy 
- Pandas
- Sklearn 
- Seaborn 
- Matplotlib 
- Jenkspy 
- Optional: Hydrogen Kernel for Atom (needed if you want to run the files in a jupyter like environment) for more info go to https://atom.io/packages/hydrogen

### Analytical Report 
Provides a analysis of the key takeaways and findings of this project and potential next steps + recommendations:
- https://github.com/noahruiz416/Homelessness_Clustering_Comparisons/blob/master/HomelessAnalysis.md

### Model Card 
Provides a brief overview of the project and various metrics, models and ethical considerations when putting the project together:
- https://github.com/noahruiz416/Homelessness_Clustering_Comparisons/blob/master/Model%20Card.md

### Deliverable Files 
Final files for the model:
- https://github.com/noahruiz416/Homelessness_Clustering_Comparisons/tree/master/Production_Files

### Prototype
Initial Exploratory Notebook Analysis of the dataset itself, treat as a draft and not the final product of this analysis:
- https://github.com/noahruiz416/Homelessness_Clustering_Comparisons/blob/master/Homeless_Clustering_Prototype.ipynb

### Data:
Dataset used for this analysis, the dataset caputures service usage for homeless individuals in Maricopa County from 2014 - 2018:
- https://github.com/noahruiz416/Homelessness_Clustering_Comparisons/tree/master/Data

### Data Dictionary:
Description of each of the fields in the dataset, good place to start for understanding the project:
- https://github.com/noahruiz416/Homelessness_Clustering_Comparisons/blob/master/Data%20Dictionary.md

## API
This API takes the service counts of one person and assigns them to one of the five usage clusters.

### Run it
```bash
pip install -r requirements.txt
uvicorn service.app:app          # docs at http://localhost:8000/docs
```
Or with Docker: `docker build -t usage-clusters . && docker run -p 8000:8000 usage-clusters`

The trained model is in `service/artifacts`, so the API works without retraining.

Set `API_KEY` before exposing the API publicly. After this, every route except `/health` and the docs pages needs the same value in the `X-API-Key` header and answers 401 without it. However, when `API_KEY` is not set the API is open, and it logs a warning at startup.
```bash
API_KEY=<long random value> uvicorn service.app:app      # or docker run -e API_KEY=...
curl localhost:8000/model -H "X-API-Key: <the same value>"
```

| Route | Purpose |
| --- | --- |
| `POST /predict` | Cluster for one person's service counts |
| `GET /model` | Break points, cluster sizes, scores and what the clusters mean |
| `GET /live/phoenix/{outcomes,demographics,exits}` | Current City of Phoenix program totals, cached for an hour. Counts from 1 to 10 are null. When Phoenix is down, `stale` is true and the last copy is returned, or 502 if there is none |
| `GET /health` | Status |

```bash
curl localhost:8000/predict -H 'content-type: application/json' -d '{"ESNights": 91, "ES": 4, "Other": 2, "CoordinatedAsses": 2}'
# {"total_usage":99,"bed_nights":91,"service_counts":8,"cluster":"Medium Use","notes":[]}
```
Send counts that cover about five years, since that is what the extract covers. A shorter period gives lower totals and therefore a lower cluster. A service that is left out counts as never used, and at least one count must be above 0.

### Data sources
- The clusters come from the 2014 - 2018 extract in `Data`. Since person-level HMIS data is not published, there is no live source to refit from. With access to a newer extract that has the same columns, run `HMIS_EXTRACT=<path or URL> python -m service.train` and restart the API. The extract needs one row per person and whole numbers from 0 up. The size of a cluster with fewer than 11 people is withheld.
- The live context comes from [Phoenix Open Data](https://www.phoenixopendata.com/dataset/homeless-solutions-client-outcomes-by-program-type), which publishes program totals from July 2023 on. Since these are aggregates, they cannot train or update the clusters.

### What the clusters mean
The clusters describe how much a person used services from 2014 to 2018. However, they do not measure need, and they are not a ranking or a priority order. Additionally, the data does not show why someone used services rarely or often.

`TotalUsage` adds bed nights to visit counts, so one shelter night counts as much as one visit to any other service. Bed nights make up 83% of all recorded use, and the 66% of people without a bed night are all in Very Low Use, whatever else they used. If the same method counts only the other services, 17% of people change cluster.

### How stable they are
`python -m service.stability` recalculates these figures from the extract in about a minute.
- A refit always gives the same clusters, in any row order, since the method has no random start.
- Across 1,000 random resamples of the extract, 0.5% of people change cluster on average and 2.2% at most.
- However, the higher breaks are less certain, because fewer people are near them. The 95% intervals are 28 to 30, 84 to 90, 158 to 174 and 294 to 346. About a quarter of the Very High Use cluster is inside the last one, so treat a total close to a break as belonging to either cluster.
- The silhouette score is between 0.848 and 0.860 for two to six clusters. Because of this, it does not single out five as the best number.

### Tests
`pip install pytest && python -m pytest tests`
