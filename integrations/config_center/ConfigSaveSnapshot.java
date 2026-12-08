package com.example.configcenter.receipt;

import com.example.configcenter.dto.request.UpsertConfigRequest;
import com.example.configcenter.dto.response.ConfigItemDto;
import com.fasterxml.jackson.annotation.JsonInclude;
import com.fasterxml.jackson.core.StreamReadFeature;
import com.fasterxml.jackson.core.json.JsonWriteFeature;
import com.fasterxml.jackson.databind.DeserializationFeature;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.json.JsonMapper;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.MessageDigest;
import java.sql.Connection;
import java.sql.DriverManager;
import java.util.HexFormat;
import java.util.Properties;
import java.util.Set;
import java.util.regex.Pattern;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.datasource.SingleConnectionDataSource;

import static org.springframework.dao.support.DataAccessUtils.singleResult;

/** Read owned H2 and MySQL fixtures with the pinned ConfigCenter receipt classes. */
public final class ConfigSaveSnapshot {
    private static final String SOURCE = "74dd7ef0b5f7f9cca46ac4541138170ecc0dae08";
    private static final String JAR = "f92b5f14d7f02e21e6fbe093bedd6edc02d365166f656ccca522761d7b5caaaf";
    private static final Path FIXTURES = Path.of(".local/rpf-256");
    private static final int MAX_INPUT = 32 * 1024;
    private static final Pattern NUMBER = Pattern.compile("[A-Za-z0-9._-]{1,128}");
    private static final Pattern TARGET = Pattern.compile("[a-f0-9]{32}");
    private static final Pattern DATABASE = Pattern.compile("rpf_fixture_[a-z0-9_]{1,40}");
    private static final Pattern SERVER_UUID = Pattern.compile("[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}");
    private static final Set<String> REQUEST_TEXT_FIELDS = Set.of(
            "app", "env", "key", "value", "description", "operator", "reason");
    private static final JsonMapper JSON = JsonMapper.builder()
            .enable(StreamReadFeature.STRICT_DUPLICATE_DETECTION)
            .enable(DeserializationFeature.FAIL_ON_TRAILING_TOKENS)
            .build();

    private ConfigSaveSnapshot() {}

    public static void main(String[] args) {
        try {
            Object result;
            if (args.length == 5 && "prepare".equals(args[0])) {
                Request request = request(args[2], args[3]);
                result = prepare(identity(args[1]), request, input(args[4]));
            } else if (args.length == 4 && "read".equals(args[0])) {
                result = read(database(args[1]), request(args[2], args[3]));
            } else if (args.length == 6 && "prepare-mysql".equals(args[0])) {
                Request request = request(args[4], args[5]);
                var before = readMysql(args[1], args[2], request);
                require(before.target().id().equals(args[3]) && before.current() != null
                        && before.current().version() == request.expected()
                        && before.receipt() == null && before.originalHistory() == null);
                result = new Intent("rpf-config-save-intent-v1", before.target(), request.operation(),
                        before.current(), request.desired());
            } else if (args.length == 5 && "read-mysql".equals(args[0])) {
                result = readMysql(args[1], args[2], request(args[3], args[4]));
            } else {
                System.err.println("ConfigSaveSnapshot prepare <fixture-id> <number> <request.json> <before.json>");
                System.err.println("ConfigSaveSnapshot read <closed-state.mv.db> <number> <request.json>");
                System.err.println("ConfigSaveSnapshot prepare-mysql <local-port> <fixture-db> <fixture-id> <number> <request.json>");
                System.err.println("ConfigSaveSnapshot read-mysql <local-port> <fixture-db> <number> <request.json>");
                System.exit(1);
                return;
            }
            System.out.write(JSON.writeValueAsBytes(result));
            System.out.println();
        } catch (Exception error) {
            System.err.println("Could not collect the owned ConfigCenter fixture evidence (" +
                    error.getClass().getSimpleName() + ").");
            System.exit(1);
        }
    }

    private static JsonNode input(String file) throws Exception {
        try (var stream = Files.newInputStream(Path.of(file))) {
            byte[] bytes = stream.readNBytes(MAX_INPUT + 1);
            require(bytes.length <= MAX_INPUT);
            JsonNode value = JSON.readTree(bytes);
            require(value != null && value.isObject());
            return value;
        }
    }

    private static String text(JsonNode value, String field) {
        JsonNode node = value.path(field);
        require(node.isTextual() && !node.textValue().isBlank());
        return node.textValue();
    }

    private static long version(JsonNode value, String field) {
        JsonNode node = value.path(field);
        require(node.isIntegralNumber() && node.canConvertToLong() && node.longValue() > 0);
        return node.longValue();
    }

    private static Request request(String number, String path) throws Exception {
        require(NUMBER.matcher(number).matches());
        JsonNode node = input(path);
        for (String field : REQUEST_TEXT_FIELDS) {
            JsonNode item = node.get(field);
            require(item == null || item.isNull() || item.isTextual());
        }
        for (String field : Set.of("app", "env", "key", "value")) {
            text(node, field);
        }
        long expected = version(node, "expectedVersion");
        var body = JSON.treeToValue(node, UpsertConfigRequest.class);
        var intent = WriteIntent.of(body);
        var binding = new Operation(intent.operation().name(), intent.app(), intent.env(), intent.objectName(),
                number, intent.digest());
        return new Request(intent, binding, expected, state(Math.addExact(expected, 1),
                body.getValue(), body.getDescription()));
    }

    private static Target identity(String id) {
        return identity(id, null, null);
    }

    private static Target identity(String id, String database, String serverUuid) {
        require(id != null && TARGET.matcher(id).matches());
        require(database == null || (serverUuid != null && SERVER_UUID.matcher(serverUuid).matches()));
        return new Target(SOURCE, JAR, id, database, serverUuid);
    }

    private static Intent prepare(Target target, Request request, JsonNode before) throws Exception {
        var operation = request.operation();
        require(operation.app().equals(text(before, "app")) && operation.env().equals(text(before, "env"))
                && operation.key().equals(text(before, "key")) && request.expected() == version(before, "version"));
        var description = before.path("description");
        require(description.isNull() || description.isTextual());
        var current = state(request.expected(), text(before, "value"), description.textValue());
        return new Intent("rpf-config-save-intent-v1", target, operation, current, request.desired());
    }

    private static Path database(String value) throws Exception {
        Path base = FIXTURES.toAbsolutePath().normalize();
        Path database = Path.of(value).toRealPath();
        require(base.equals(base.toRealPath()) && database.startsWith(base) && Files.isRegularFile(database)
                && database.getFileName().toString().equals("state.mv.db") && !database.toString().contains(";"));
        return database;
    }

    private static Snapshot read(Path database, Request request) throws Exception {
        String location = database.resolveSibling("state").toString().replace('\\', '/');
        String url = "jdbc:h2:file:" + location + ";IFEXISTS=TRUE;ACCESS_MODE_DATA=r;MODE=MySQL;TRACE_LEVEL_FILE=0";
        try (var connection = DriverManager.getConnection(url, "sa", "")) {
            return readSnapshot(connection, null, request);
        }
    }

    private static Snapshot readMysql(String rawPort, String database, Request request) throws Exception {
        int port = Integer.parseInt(rawPort);
        String user = System.getenv("RUNPROOF_CONFIG_MYSQL_READER");
        String password = System.getenv("RUNPROOF_CONFIG_MYSQL_PASSWORD");
        require(port >= 1024 && port <= 65535 && DATABASE.matcher(database).matches()
                && user != null && !user.isBlank() && !"root".equalsIgnoreCase(user)
                && password != null && !password.isEmpty());
        var properties = new Properties();
        properties.setProperty("user", user);
        properties.setProperty("password", password);
        properties.setProperty("sslMode", "REQUIRED");
        properties.setProperty("connectTimeout", "5000");
        properties.setProperty("socketTimeout", "8000");
        properties.setProperty("readOnlyPropagatesToServer", "true");
        String url = "jdbc:mysql://127.0.0.1:" + port + "/" + database;
        try (var connection = DriverManager.getConnection(url, properties)) {
            return readSnapshot(connection, database, request);
        }
    }

    private static Snapshot readSnapshot(Connection connection, String mysqlDatabase, Request request) throws Exception {
        connection.setTransactionIsolation(Connection.TRANSACTION_REPEATABLE_READ);
        connection.setReadOnly(true);
        require(connection.isReadOnly());
        connection.setAutoCommit(false);
        var datasource = new SingleConnectionDataSource(connection, true);
        var jdbc = new JdbcTemplate(datasource);
        jdbc.setQueryTimeout(5);
        String serverUuid = mysqlDatabase == null ? null : jdbc.queryForObject("""
                SELECT @@server_uuid FROM DUAL
                WHERE DATABASE()=? AND @@session.transaction_read_only=1
                  AND @@session.transaction_isolation='REPEATABLE-READ'
                """, String.class, mysqlDatabase);
        Target target = identity(jdbc.queryForObject("SELECT id FROM rpf_fixture_identity", String.class),
                mysqlDatabase, serverUuid);
        var op = request.operation();
        var current = singleResult(jdbc.query("""
                SELECT id, version, config_value, description
                FROM config_item WHERE app=? AND env=? AND config_key=?
                """, (row, index) -> new Item(row.getLong(1), row.getLong(2), row.getString(3), row.getString(4)),
                op.app(), op.env(), op.key()));
        Item history = null;
        int historyCount = 0;
        if (current != null) {
            history = singleResult(jdbc.query("""
                    SELECT owner_id, version, config_value, description
                    FROM config_item_history WHERE owner_id=? AND version=?
                    """, (row, index) -> new Item(row.getLong(1), row.getLong(2), row.getString(3), row.getString(4)),
                    current.owner(), request.desired().version()));
            historyCount = jdbc.queryForObject(
                    "SELECT COUNT(*) FROM config_item_history WHERE owner_id=?", Integer.class, current.owner());
        }
        Long revision = singleResult(jdbc.query(
                "SELECT revision FROM config_namespace_revision WHERE app=? AND env=?",
                (row, index) -> row.getLong(1), op.app(), op.env()));
        var stored = new WriteReceiptStore(datasource).find(request.intent(),
                op.number().getBytes(StandardCharsets.US_ASCII)).orElse(null);
        var result = new Snapshot("rpf-config-save-snapshot-v1", target, op, state(current), state(history),
                historyCount, revision == null ? 0 : revision, receipt(stored, request.intent()));
        connection.rollback();
        return result;
    }

    private static Receipt receipt(WriteReceiptStore.Stored stored, WriteIntent intent) throws Exception {
        if (stored == null) {
            return null;
        }
        try {
            if (!IdempotentWrites.matchesReceipt(stored, intent)) {
                return new Receipt("DIFFERENT_REQUEST", null);
            }
            var data = new WriteReceiptCodec(JSON).decode(stored.snapshot(), intent, ConfigItemDto.class);
            return new Receipt("MATCHING_RECEIPT", state(data.getVersion(), data.getValue(), data.getDescription()));
        } catch (IllegalStateException error) {
            return new Receipt("INVALID_RECEIPT", null);
        }
    }

    private static State state(Item item) throws Exception {
        return item == null ? null : state(item.version(), item.value(), item.description());
    }

    private static State state(long version, String value, String description) throws Exception {
        require(version > 0 && value != null);
        byte[] bytes = JSON.writer().with(JsonWriteFeature.ESCAPE_NON_ASCII.mappedFeature())
                .writeValueAsBytes(new String[]{value, description});
        String digest = HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(bytes));
        return new State(version, digest);
    }

    private static void require(boolean condition) {
        if (!condition) {
            throw new IllegalArgumentException("Unexpected ConfigCenter fixture identity or content");
        }
    }

    private record State(long version, String settingsSha256) {}
    private record Target(String sourceCommit, String jarSha256, String id,
                          @JsonInclude(JsonInclude.Include.NON_NULL) String database,
                          @JsonInclude(JsonInclude.Include.NON_NULL) String serverUuid) {}
    private record Operation(String kind, String app, String env, String key, String number, String intentSha256) {}
    private record Request(WriteIntent intent, Operation operation, long expected, State desired) {}
    private record Item(long owner, long version, String value, String description) {}
    private record Receipt(String status, State result) {}
    private record Intent(String schema, Target target, Operation operation, State before, State desired) {}
    private record Snapshot(String schema, Target target, Operation operation, State current, State originalHistory,
                            int historyCount, long namespaceRevision, Receipt receipt) {}
}
