import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.Timeout;

import static org.junit.jupiter.api.Assertions.*;

/** Executes the documented memory tutorial through its real ReactAgent. */
@Timeout(30)
class TutorialMemoryDocsTest {
    @Test
    void tutorialReadsUserIdFromFrameworkInjectedMetadata() throws Exception {
        ScriptedChatModel model = new ScriptedChatModel(ScriptedChatModel.exchange(
                "get_user_info", "{\"query\":\"获取用户信息\"}",
                response -> assertTrue(response.contains("用户是 John Smith"), response)));

        UserInfoTool.readUserInfo(model);

        model.verifyComplete();
    }
}
