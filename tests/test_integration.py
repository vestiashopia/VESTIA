"""
Tests d'intégration VESTIA — vérifie que tous les services et la couche données
sont correctement liés et configurés pour fonctionner ensemble.

Ces tests valident la cohérence SANS avoir besoin de Docker.
"""

import os
import yaml
import ast

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _load_yaml(path):
    with open(os.path.join(ROOT, path), "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def _read_file(path):
    with open(os.path.join(ROOT, path), "r", encoding="utf-8") as f:
        return f.read()


# ═══════════════════════════════════════════════════════════════
#  1. DOCKER-COMPOSE UNIFIÉ — structure et liens
# ═══════════════════════════════════════════════════════════════

class TestDockerComposeUnified:
    def setup_method(self):
        self.config = _load_yaml("docker-compose.yml")
        self.services = self.config["services"]

    def test_all_15_services_present(self):
        expected = [
            "api-gateway", "auth-service", "catalog-service", "stock-service",
            "orders-service", "payment-service", "notification-service",
            "zookeeper", "kafka", "kafka-init", "minio", "minio-init",
            "spark-master", "spark-worker", "dashboard-api",
        ]
        for svc in expected:
            assert svc in self.services, f"Service '{svc}' manquant dans docker-compose.yml"

    def test_single_network(self):
        networks = self.config.get("networks", {})
        assert "vestia" in networks
        for name, svc in self.services.items():
            svc_networks = svc.get("networks", [])
            if svc_networks:
                assert "vestia" in svc_networks, f"{name} n'est pas sur le réseau 'vestia'"

    def test_gateway_depends_on_all_microservices(self):
        gw_deps = self.services["api-gateway"].get("depends_on", [])
        for svc in ["auth-service", "catalog-service", "stock-service",
                     "orders-service", "payment-service", "notification-service"]:
            assert svc in gw_deps, f"Gateway ne dépend pas de {svc}"

    def test_orders_depends_on_catalog_stock_payment(self):
        deps = self.services["orders-service"].get("depends_on", [])
        assert "catalog-service" in deps
        assert "stock-service" in deps
        assert "payment-service" in deps

    def test_stock_depends_on_catalog(self):
        deps = self.services["stock-service"].get("depends_on", [])
        assert "catalog-service" in deps

    def test_kafka_depends_on_zookeeper(self):
        deps = self.services["kafka"].get("depends_on", [])
        assert "zookeeper" in deps

    def test_dashboard_depends_on_minio_and_kafka(self):
        deps = self.services["dashboard-api"].get("depends_on", [])
        assert "minio" in deps
        assert "kafka" in deps

    def test_spark_worker_depends_on_master(self):
        deps = self.services["spark-worker"].get("depends_on", [])
        assert "spark-master" in deps


# ═══════════════════════════════════════════════════════════════
#  2. INTER-SERVICE URLS — les services se trouvent entre eux
# ═══════════════════════════════════════════════════════════════

class TestInterServiceLinks:
    def setup_method(self):
        self.config = _load_yaml("docker-compose.yml")
        self.services = self.config["services"]

    def test_orders_knows_catalog_url(self):
        env = self.services["orders-service"]["environment"]
        assert env["CATALOG_SERVICE_URL"] == "http://catalog-service:8082"

    def test_orders_knows_stock_url(self):
        env = self.services["orders-service"]["environment"]
        assert env["STOCK_SERVICE_URL"] == "http://stock-service:8083"

    def test_orders_knows_payment_url(self):
        env = self.services["orders-service"]["environment"]
        assert env["PAYMENT_SERVICE_URL"] == "http://payment-service:8085"

    def test_orders_knows_notification_url(self):
        env = self.services["orders-service"]["environment"]
        assert env["NOTIFICATION_SERVICE_URL"] == "http://notification-service:8087"

    def test_payment_knows_orders_url(self):
        env = self.services["payment-service"]["environment"]
        assert env["ORDERS_SERVICE_URL"] == "http://orders-service:8084"

    def test_stock_knows_catalog_url(self):
        env = self.services["stock-service"]["environment"]
        assert env["CATALOG_BASE_URL"] == "http://catalog-service:8082"

    def test_all_services_share_jwt_secret(self):
        jwt_services = ["auth-service", "catalog-service", "stock-service",
                        "orders-service", "payment-service", "notification-service"]
        for svc in jwt_services:
            env = self.services[svc]["environment"]
            assert "JWT_SECRET" in env, f"{svc} n'a pas JWT_SECRET"
            assert "JWT_ISSUER" in env, f"{svc} n'a pas JWT_ISSUER"


# ═══════════════════════════════════════════════════════════════
#  3. KAFKA — les services publient dans Kafka
# ═══════════════════════════════════════════════════════════════

class TestKafkaIntegration:
    def setup_method(self):
        self.config = _load_yaml("docker-compose.yml")
        self.services = self.config["services"]

    def test_microservices_have_kafka_bootstrap(self):
        kafka_services = ["orders-service", "payment-service", "notification-service"]
        for svc in kafka_services:
            env = self.services[svc]["environment"]
            assert "KAFKA_BOOTSTRAP_SERVERS" in env, f"{svc} n'a pas KAFKA_BOOTSTRAP_SERVERS"
            assert env["KAFKA_BOOTSTRAP_SERVERS"] == "kafka:9092"

    def test_dashboard_has_kafka_bootstrap(self):
        env = self.services["dashboard-api"]["environment"]
        assert env["KAFKA_BOOTSTRAP_SERVERS"] == "kafka:9092"

    def test_kafka_init_creates_all_topics(self):
        command = self.services["kafka-init"]["command"]
        topics = [
            "vestia.orders.events",
            "vestia.payments.events",
            "vestia.stock.events",
            "vestia.clicks.events",
            "vestia.notifications.events",
        ]
        for topic in topics:
            assert topic in command, f"Topic '{topic}' non créé par kafka-init"

    def test_kafka_topics_match_producer_schema(self):
        import sys
        sys.path.insert(0, os.path.join(ROOT, "data", "kafka", "producers"))
        from event_schema import TOPICS
        command = self.services["kafka-init"]["command"]
        for topic in TOPICS.values():
            assert topic in command, f"Topic '{topic}' du schema absent de kafka-init"


# ═══════════════════════════════════════════════════════════════
#  4. MINIO / LAKEHOUSE — Spark écrit dans les bonnes zones
# ═══════════════════════════════════════════════════════════════

class TestLakehouseIntegration:
    def test_minio_init_creates_4_zones(self):
        config = _load_yaml("docker-compose.yml")
        command = config["services"]["minio-init"]["command"]
        for zone in ["bronze", "silver", "gold", "platinum"]:
            assert f"vestia/{zone}" in command, f"Zone '{zone}' non créée par minio-init"

    def test_spark_jobs_write_to_bronze_and_silver(self):
        for job in ["stream_orders.py", "stream_clicks.py"]:
            content = _read_file(f"data/spark/jobs/{job}")
            assert "s3a://bronze/" in content, f"{job} n'écrit pas dans bronze"
            assert "s3a://silver/" in content, f"{job} n'écrit pas dans silver"

    def test_spark_jobs_read_correct_kafka_topics(self):
        orders_job = _read_file("data/spark/jobs/stream_orders.py")
        clicks_job = _read_file("data/spark/jobs/stream_clicks.py")
        assert "vestia.orders.events" in orders_job
        assert "vestia.clicks.events" in clicks_job

    def test_dashboard_api_reads_4_zones(self):
        content = _read_file("data/dashboard-api/app/main.py")
        assert '"bronze"' in content
        assert '"silver"' in content
        assert '"gold"' in content
        assert '"platinum"' in content

    def test_dashboard_connects_to_minio(self):
        config = _load_yaml("docker-compose.yml")
        env = config["services"]["dashboard-api"]["environment"]
        assert env["MINIO_ENDPOINT"] == "minio:9000"


# ═══════════════════════════════════════════════════════════════
#  5. NGINX GATEWAY — toutes les routes existent
# ═══════════════════════════════════════════════════════════════

class TestNginxRouting:
    def setup_method(self):
        self.nginx = _read_file("backend/gateway/nginx.conf")

    def test_routes_all_services(self):
        routes = {
            "auth-service:8081": ["/api/v1/auth", "/api/v1/users", "/api/v1/roles"],
            "catalog-service:8082": ["/api/v1/products"],
            "stock-service:8083": ["/api/v1/inventory"],
            "orders-service:8084": ["/api/v1/cart", "/api/v1/orders"],
            "payment-service:8085": ["/api/v1/payments"],
            "notification-service:8087": ["/api/v1/notifications"],
        }
        for upstream, paths in routes.items():
            assert upstream in self.nginx, f"Upstream '{upstream}' absent de nginx.conf"
            for path in paths:
                assert path in self.nginx, f"Route '{path}' absente de nginx.conf"

    def test_public_routes_no_auth(self):
        assert "/api/v1/auth/login" in self.nginx
        assert "/api/v1/auth/register" in self.nginx
        assert "/api/v1/products" in self.nginx

    def test_gateway_volume_points_to_nginx_conf(self):
        config = _load_yaml("docker-compose.yml")
        volumes = config["services"]["api-gateway"]["volumes"]
        assert any("nginx.conf" in v for v in volumes)


# ═══════════════════════════════════════════════════════════════
#  6. PORTS — pas de conflits
# ═══════════════════════════════════════════════════════════════

class TestPortConflicts:
    def test_no_duplicate_exposed_ports(self):
        config = _load_yaml("docker-compose.yml")
        host_ports = []
        for name, svc in config["services"].items():
            for port_mapping in svc.get("ports", []):
                port_str = str(port_mapping)
                if ":" in port_str:
                    host_port = port_str.split(":")[0].strip('"')
                    assert host_port not in host_ports, \
                        f"Port {host_port} en conflit (service: {name})"
                    host_ports.append(host_port)


# ═══════════════════════════════════════════════════════════════
#  7. DOCKERFILES — tous les services en ont un
# ═══════════════════════════════════════════════════════════════

class TestDockerfiles:
    def test_all_buildable_services_have_dockerfile(self):
        services_with_build = [
            "backend/services/auth-service",
            "backend/services/catalog-service",
            "backend/services/stock-service",
            "backend/services/orders-service",
            "backend/services/payment-service",
            "backend/services/notification-service",
            "data/dashboard-api",
        ]
        for svc in services_with_build:
            path = os.path.join(ROOT, svc, "Dockerfile")
            assert os.path.exists(path), f"Dockerfile manquant : {svc}"


# ═══════════════════════════════════════════════════════════════
#  8. ENV — .env.example couvre toutes les variables
# ═══════════════════════════════════════════════════════════════

class TestEnvConfig:
    def test_root_env_example_exists(self):
        assert os.path.exists(os.path.join(ROOT, ".env.example"))

    def test_env_example_has_all_required_vars(self):
        env_content = _read_file(".env.example")
        required_vars = [
            "JWT_SECRET", "JWT_ISSUER", "DATABASE_URL", "MONGODB_URI",
            "ORDERS_DATABASE_URL", "PAYMENTS_DATABASE_URL",
            "NOTIFICATIONS_DATABASE_URL", "SMTP_HOST", "SMTP_FROM",
            "MINIO_ROOT_USER", "MINIO_ROOT_PASSWORD",
        ]
        for var in required_vars:
            assert var in env_content, f"Variable '{var}' absente de .env.example"


# ═══════════════════════════════════════════════════════════════
#  9. SAGA PATTERN — Orders orchestre, les autres répondent
# ═══════════════════════════════════════════════════════════════

class TestSagaOrchestration:
    def test_orders_is_the_only_orchestrator(self):
        """Seul orders-service appelle d'autres services (sauf stock→catalog)."""
        config = _load_yaml("docker-compose.yml")
        services = config["services"]

        orders_env = services["orders-service"]["environment"]
        assert "CATALOG_SERVICE_URL" in orders_env
        assert "STOCK_SERVICE_URL" in orders_env
        assert "PAYMENT_SERVICE_URL" in orders_env
        assert "NOTIFICATION_SERVICE_URL" in orders_env

        notif_env = services["notification-service"]["environment"]
        assert "ORDERS_SERVICE_URL" not in notif_env
        assert "CATALOG_SERVICE_URL" not in notif_env

    def test_payment_only_calls_back_orders(self):
        config = _load_yaml("docker-compose.yml")
        payment_env = config["services"]["payment-service"]["environment"]
        assert "ORDERS_SERVICE_URL" in payment_env
        assert "CATALOG_SERVICE_URL" not in payment_env
        assert "STOCK_SERVICE_URL" not in payment_env
