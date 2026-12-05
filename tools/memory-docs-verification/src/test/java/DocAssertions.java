import static org.junit.jupiter.api.Assertions.*;

/** Assertions shared by model-backed and direct tool-node verification. */
final class DocAssertions {
    private DocAssertions() {}

    static void assertJsonContains(String actual, String... fragments) {
        // Values in these structured examples contain no whitespace. Ignore
        // JSON formatting and property order without tying the checks to one
        // Jackson major version used internally by the two framework releases.
        String normalized = actual.replaceAll("\\s+", "");
        for (String fragment : fragments) {
            assertTrue(normalized.contains(fragment),
                    () -> "Expected actual tool JSON to contain " + fragment + "; got: " + actual);
        }
    }
}
