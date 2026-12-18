"""
Point d'entrée du pipeline : une seule application Spark qui lance tous les flux
(commandes, clics, paiements/stock/notifications). Un seul driver suffit au cluster
de démo (1 worker) et évite que plusieurs applications se disputent ses cœurs.

Lancé automatiquement par le service docker-compose « spark-streaming ».
"""

import stream_clicks
import stream_operations
import stream_orders


def main():
    spark = stream_orders.create_spark_session("VESTIA Data Pipeline")
    spark.sparkContext.setLogLevel("WARN")

    queries = []
    queries += stream_orders.start_queries(spark)
    queries += stream_clicks.start_queries(spark)
    queries += stream_operations.start_queries(spark)
    print(f"[VESTIA] {len(queries)} flux démarrés : {[q.name for q in queries]}", flush=True)

    spark.streams.awaitAnyTermination()


if __name__ == "__main__":
    main()
