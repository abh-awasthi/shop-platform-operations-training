import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpServer;
import java.io.IOException;
import java.net.InetSocketAddress;
import java.net.URLDecoder;
import java.nio.charset.StandardCharsets;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.Executors;
import java.util.concurrent.ThreadLocalRandom;
import java.util.concurrent.atomic.AtomicLong;
import java.util.concurrent.atomic.LongAdder;

public final class Main {
    private static final double[] BUCKETS = {0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 0.75, 1.0, 2.5};
    private static final LongAdder[] HISTOGRAM_BUCKETS = new LongAdder[BUCKETS.length];
    private static final LongAdder HISTOGRAM_COUNT = new LongAdder();
    private static final DoubleAdderValue HISTOGRAM_SUM = new DoubleAdderValue();
    private static final Map<Integer, LongAdder> REQUESTS_BY_STATUS = new ConcurrentHashMap<>();
    private static final LongAdder DEMO_SUCCESSES = new LongAdder();
    private static final LongAdder DEMO_FAILURES = new LongAdder();
    private static final AtomicLong QUEUE_DEPTH = new AtomicLong();
    private static volatile long errorsUntilMillis;
    private static volatile long slowUntilMillis;
    private static volatile long queueUntilMillis;

    static {
        for (int i = 0; i < HISTOGRAM_BUCKETS.length; i++) {
            HISTOGRAM_BUCKETS[i] = new LongAdder();
        }
    }

    private Main() {}

    public static void main(String[] args) throws IOException {
        int port = Integer.parseInt(System.getenv().getOrDefault("PORT", "8081"));
        HttpServer server = HttpServer.create(new InetSocketAddress("0.0.0.0", port), 0);
        server.setExecutor(Executors.newFixedThreadPool(4));
        server.createContext("/healthz", exchange -> respond(exchange, 200, "ok\n"));
        server.createContext("/metrics", Main::metrics);
        server.createContext("/work", Main::work);
        server.createContext("/demo/trigger", Main::trigger);
        server.start();
        startSyntheticTraffic();
        System.out.println("Java metrics demo listening on port " + port);
    }

    private static void work(HttpExchange exchange) throws IOException {
        long start = System.nanoTime();
        String outcome = queryParameter(exchange, "outcome");
        int delayMs = parseDelay(queryParameter(exchange, "delayMs"));
        if (delayMs > 0) {
            try {
                Thread.sleep(delayMs);
            } catch (InterruptedException exception) {
                Thread.currentThread().interrupt();
                respond(exchange, 503, "interrupted\n");
                return;
            }
        }

        int status = "error".equals(outcome) ? 500 : 200;
        observeRequest(status, (System.nanoTime() - start) / 1_000_000_000.0);
        if (status == 200) {
            DEMO_SUCCESSES.increment();
        } else {
            DEMO_FAILURES.increment();
        }
        respond(exchange, status, status == 200 ? "work completed\n" : "simulated failure\n");
    }

    private static void trigger(HttpExchange exchange) throws IOException {
        String scenario = queryParameter(exchange, "scenario");
        long until = System.currentTimeMillis() + 5 * 60_000L;
        switch (scenario == null ? "" : scenario) {
            case "errors" -> errorsUntilMillis = until;
            case "slow" -> slowUntilMillis = until;
            case "queue" -> queueUntilMillis = until;
            default -> {
                respond(exchange, 400, "Use scenario=errors, scenario=slow, or scenario=queue\n");
                return;
            }
        }
        respond(exchange, 200, "Started " + scenario + " scenario for 5 minutes\n");
    }

    private static void startSyntheticTraffic() {
        Thread simulator = new Thread(() -> {
            while (!Thread.currentThread().isInterrupted()) {
                long now = System.currentTimeMillis();
                boolean errorScenario = now < errorsUntilMillis;
                boolean slowScenario = now < slowUntilMillis;
                boolean queueScenario = now < queueUntilMillis;

                int status = errorScenario && ThreadLocalRandom.current().nextInt(10) < 8 ? 500 : 200;
                double duration = slowScenario
                        ? 0.9 + ThreadLocalRandom.current().nextDouble(0.3)
                        : 0.02 + ThreadLocalRandom.current().nextDouble(0.08);
                observeRequest(status, duration);
                if (status == 200) {
                    DEMO_SUCCESSES.increment();
                } else {
                    DEMO_FAILURES.increment();
                }

                long depth = queueScenario
                        ? 75 + ThreadLocalRandom.current().nextInt(26)
                        : ThreadLocalRandom.current().nextInt(6);
                QUEUE_DEPTH.set(depth);

                try {
                    Thread.sleep(2_000);
                } catch (InterruptedException exception) {
                    Thread.currentThread().interrupt();
                }
            }
        }, "synthetic-traffic");
        simulator.setDaemon(true);
        simulator.start();
    }

    private static void observeRequest(int status, double durationSeconds) {
        REQUESTS_BY_STATUS.computeIfAbsent(status, ignored -> new LongAdder()).increment();
        HISTOGRAM_COUNT.increment();
        HISTOGRAM_SUM.add(durationSeconds);
        for (int i = 0; i < BUCKETS.length; i++) {
            if (durationSeconds <= BUCKETS[i]) {
                HISTOGRAM_BUCKETS[i].increment();
            }
        }
    }

    private static void metrics(HttpExchange exchange) throws IOException {
        Runtime runtime = Runtime.getRuntime();
        long usedHeap = runtime.totalMemory() - runtime.freeMemory();
        StringBuilder body = new StringBuilder();
        body.append("# HELP training_http_requests_total Synthetic and manually generated HTTP requests.\n")
                .append("# TYPE training_http_requests_total counter\n");
        REQUESTS_BY_STATUS.entrySet().stream().sorted(Map.Entry.comparingByKey()).forEach(entry ->
                body.append("training_http_requests_total{route=\"/work\",status=\"")
                        .append(entry.getKey()).append("\"} ").append(entry.getValue().sum()).append('\n'));

        body.append("# HELP training_http_request_duration_seconds Request duration histogram.\n")
                .append("# TYPE training_http_request_duration_seconds histogram\n");
        for (int i = 0; i < BUCKETS.length; i++) {
            body.append("training_http_request_duration_seconds_bucket{route=\"/work\",le=\"")
                    .append(BUCKETS[i]).append("\"} ").append(HISTOGRAM_BUCKETS[i].sum()).append('\n');
        }
        body.append("training_http_request_duration_seconds_bucket{route=\"/work\",le=\"+Inf\"} ")
                .append(HISTOGRAM_COUNT.sum()).append('\n')
                .append("training_http_request_duration_seconds_sum{route=\"/work\"} ")
                .append(HISTOGRAM_SUM.sum()).append('\n')
                .append("training_http_request_duration_seconds_count{route=\"/work\"} ")
                .append(HISTOGRAM_COUNT.sum()).append('\n')
                .append("# HELP training_demo_events_total Synthetic demo outcomes.\n")
                .append("# TYPE training_demo_events_total counter\n")
                .append("training_demo_events_total{result=\"success\"} ").append(DEMO_SUCCESSES.sum()).append('\n')
                .append("training_demo_events_total{result=\"failure\"} ").append(DEMO_FAILURES.sum()).append('\n')
                .append("# HELP training_demo_queue_depth Synthetic demo work queue depth.\n")
                .append("# TYPE training_demo_queue_depth gauge\n")
                .append("training_demo_queue_depth ").append(QUEUE_DEPTH.get()).append('\n')
                .append("# HELP training_jvm_memory_used_bytes JVM heap bytes currently used.\n")
                .append("# TYPE training_jvm_memory_used_bytes gauge\n")
                .append("training_jvm_memory_used_bytes{area=\"heap\"} ").append(usedHeap).append('\n')
                .append("# HELP training_jvm_memory_max_bytes Maximum JVM heap bytes.\n")
                .append("# TYPE training_jvm_memory_max_bytes gauge\n")
                .append("training_jvm_memory_max_bytes{area=\"heap\"} ").append(runtime.maxMemory()).append('\n')
                .append("# HELP training_jvm_threads_live Number of live JVM threads.\n")
                .append("# TYPE training_jvm_threads_live gauge\n")
                .append("training_jvm_threads_live ").append(Thread.activeCount()).append('\n');
        exchange.getResponseHeaders().set("Content-Type", "text/plain; version=0.0.4; charset=utf-8");
        respond(exchange, 200, body.toString());
    }

    private static String queryParameter(HttpExchange exchange, String name) {
        String query = exchange.getRequestURI().getRawQuery();
        if (query == null) {
            return null;
        }
        for (String part : query.split("&")) {
            String[] pair = part.split("=", 2);
            if (URLDecoder.decode(pair[0], StandardCharsets.UTF_8).equals(name)) {
                return pair.length == 2 ? URLDecoder.decode(pair[1], StandardCharsets.UTF_8) : "";
            }
        }
        return null;
    }

    private static int parseDelay(String value) {
        if (value == null || value.isBlank()) {
            return 0;
        }
        try {
            return Math.max(0, Math.min(5_000, Integer.parseInt(value)));
        } catch (NumberFormatException exception) {
            return 0;
        }
    }

    private static void respond(HttpExchange exchange, int status, String message) throws IOException {
        byte[] response = message.getBytes(StandardCharsets.UTF_8);
        exchange.sendResponseHeaders(status, response.length);
        try (var output = exchange.getResponseBody()) {
            output.write(response);
        }
    }

    private static final class DoubleAdderValue {
        private double value;

        synchronized void add(double amount) {
            value += amount;
        }

        synchronized double sum() {
            return value;
        }
    }
}
