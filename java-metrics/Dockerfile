FROM eclipse-temurin:21-jdk-jammy AS build

WORKDIR /src
COPY Main.java .
RUN javac --add-modules jdk.httpserver -d /out Main.java

FROM eclipse-temurin:21-jre-jammy

WORKDIR /app
COPY --from=build /out/ .
USER 10001:10001
EXPOSE 8081
CMD ["java", "--add-modules", "jdk.httpserver", "-cp", "/app", "Main"]
