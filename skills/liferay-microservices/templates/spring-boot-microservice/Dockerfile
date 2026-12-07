FROM eclipse-temurin:21-jre
# LDM's health check calls the readiness path with curl.
RUN apt-get update && apt-get install -y --no-install-recommends curl && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY . /app
# deploy_microservice.py puts the local LDM certificate authority next to the jar, so the service
# trusts Liferay's https address; elsewhere the file is absent and the JVM's defaults apply.
RUN if [ -f /app/ldm-root-ca.pem ]; then keytool -importcert -noprompt -cacerts -storepass changeit -alias ldm-root-ca -file /app/ldm-root-ca.pem; fi
EXPOSE 58081
CMD ["sh", "-c", "exec java -jar /app/*.jar"]
