import java.util.List;
import java.util.Map;

import com.alibaba.cloud.ai.graph.store.StoreItem;
import com.alibaba.cloud.ai.graph.store.stores.MemoryStore;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.Timeout;

import static org.junit.jupiter.api.Assertions.*;

/** Tests the complete Java classes extracted verbatim from the MDX code blocks. */
@Timeout(30)
class MemoryDocsTest {
    @Test
    void readMemoryUsesTheConfiguredStoreAndReturnsSeededData() throws Exception {
        MemoryStore store = new MemoryStore();
        ScriptedChatModel model = new ScriptedChatModel(ScriptedChatModel.exchange(
                "getUserInfo", "{\"namespace\":[\"users\"],\"key\":\"user_123\"}",
                response -> ScriptedChatModel.assertJsonContains(response,
                        "\"message\":\"找到用户信息\"", "\"name\":\"张三\"", "\"language\":\"中文\"")));

        ReadMemoryExample.readMemory(model, store);

        model.verifyComplete();
        assertEquals(Map.of("name", "张三", "language", "中文"),
                store.getItem(List.of("users"), "user_123").orElseThrow().getValue());
    }

    @Test
    void readMemoryReturnsNotFoundForAnAbsentKey() throws Exception {
        MemoryStore store = new MemoryStore();
        ScriptedChatModel model = new ScriptedChatModel(ScriptedChatModel.exchange(
                "getUserInfo", "{\"namespace\":[\"users\"],\"key\":\"missing-user\"}",
                response -> ScriptedChatModel.assertJsonContains(response,
                        "\"message\":\"未找到用户\"", "\"value\":{}")));

        ReadMemoryExample.readMemory(model, store);

        model.verifyComplete();
        assertTrue(store.getItem(List.of("users"), "missing-user").isEmpty());
    }

    @Test
    void writeMemoryChangesTheConfiguredStore() throws Exception {
        MemoryStore store = new MemoryStore();
        assertTrue(store.getItem(List.of("users"), "user_123").isEmpty());
        ScriptedChatModel model = new ScriptedChatModel(ScriptedChatModel.exchange(
                "saveUserInfo",
                "{\"namespace\":[\"users\"],\"key\":\"user_123\",\"value\":{\"name\":\"张三\"}}",
                response -> ScriptedChatModel.assertJsonContains(response,
                        "\"message\":\"成功保存用户信息\"", "\"name\":\"张三\"")));

        WriteMemoryExample.writeMemory(model, store);

        model.verifyComplete();
        assertEquals(Map.of("name", "张三"),
                store.getItem(List.of("users"), "user_123").orElseThrow().getValue());
    }

    @Test
    void differentThreadsReadTheSameStoreWithoutReusingConversationHistory() throws Exception {
        MemoryStore sharedStore = new MemoryStore();
        ScriptedChatModel model = new ScriptedChatModel(
                ScriptedChatModel.exchange("saveMemory",
                        "{\"namespace\":[\"preferences\"],\"key\":\"user_003_preference\",\"value\":{\"language\":\"中文\"}}",
                        response -> {
                            ScriptedChatModel.assertJsonContains(response,
                                    "\"message\":\"已保存\"", "\"language\":\"中文\"");
                            // Assert the side effect before the second session starts.
                            assertEquals(Map.of("language", "中文"), sharedStore.getItem(
                                    List.of("preferences"), "user_003_preference").orElseThrow().getValue());
                        }),
                ScriptedChatModel.exchange("getMemory",
                        "{\"namespace\":[\"preferences\"],\"key\":\"user_003_preference\"}",
                        response -> ScriptedChatModel.assertJsonContains(response,
                                "\"message\":\"找到\"", "\"language\":\"中文\"")));

        CrossSessionMemoryExample.crossSessionMemory(model, sharedStore);

        model.verifyComplete();
        StoreItem stored = sharedStore.getItem(List.of("preferences"), "user_003_preference").orElseThrow();
        assertEquals(Map.of("language", "中文"), stored.getValue());
        // The docs promise sharing an in-process Store, not restart persistence.
        assertTrue(new MemoryStore().getItem(List.of("preferences"), "user_003_preference").isEmpty());
    }
}
