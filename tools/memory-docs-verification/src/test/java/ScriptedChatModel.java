import java.util.ArrayList;
import java.util.List;
import java.util.function.Consumer;

import org.springframework.ai.chat.messages.AssistantMessage;
import org.springframework.ai.chat.messages.Message;
import org.springframework.ai.chat.messages.ToolResponseMessage;
import org.springframework.ai.chat.messages.UserMessage;
import org.springframework.ai.chat.model.ChatModel;
import org.springframework.ai.chat.model.ChatResponse;
import org.springframework.ai.chat.model.Generation;
import org.springframework.ai.chat.prompt.Prompt;
import reactor.core.publisher.Flux;

import static org.junit.jupiter.api.Assertions.*;

/**
 * Scripts model responses only. Tool contexts, tool execution, graph state, and
 * memory stores are the real published framework implementation.
 *
 * Each exchange requests one tool, then checks the actual ToolResponseMessage
 * delivered back by ReactAgent before returning a deliberately uninformative
 * final answer. No expected memory value is emitted as an assistant answer.
 */
final class ScriptedChatModel implements ChatModel {
    record Exchange(String toolName, String arguments, Consumer<String> verifyResponse) {}

    private final List<Exchange> exchanges;
    private final List<String> observedResponses = new ArrayList<>();
    private int calls;

    ScriptedChatModel(Exchange... exchanges) {
        this.exchanges = List.of(exchanges);
    }

    static Exchange exchange(String toolName, String arguments, Consumer<String> verifyResponse) {
        return new Exchange(toolName, arguments, verifyResponse);
    }

    @Override
    public synchronized ChatResponse call(Prompt prompt) {
        int exchangeIndex = calls / 2;
        assertTrue(exchangeIndex < exchanges.size(),
                "Unexpected model call: the real agent did not stop after its tool result");
        Exchange exchange = exchanges.get(exchangeIndex);
        String callId = "documented-tool-call-" + exchangeIndex;
        AssistantMessage output;
        if (calls % 2 == 0) {
            // Every exchange in these examples starts a new invocation/thread.
            // In the cross-session example this also rules out answering from
            // the previous thread's conversation history instead of the Store.
            List<Message> messages = prompt.getInstructions();
            assertEquals(1L, messages.stream().filter(UserMessage.class::isInstance).count(),
                    "A new thread must begin with exactly its own user message");
            assertFalse(messages.stream().anyMatch(ToolResponseMessage.class::isInstance),
                    "The fresh invocation must not inherit the previous thread's tool results");
            output = AssistantMessage.builder().content("")
                    .toolCalls(List.of(new AssistantMessage.ToolCall(callId, "function",
                            exchange.toolName(), exchange.arguments())))
                    .build();
        } else {
            List<Message> messages = prompt.getInstructions();
            assertFalse(messages.isEmpty());
            Message last = messages.get(messages.size() - 1);
            ToolResponseMessage response = assertInstanceOf(ToolResponseMessage.class, last,
                    "ReactAgent must execute the requested tool before calling the model again");
            assertEquals(1, response.getResponses().size());
            ToolResponseMessage.ToolResponse toolResult = response.getResponses().get(0);
            assertEquals(callId, toolResult.id());
            assertEquals(exchange.toolName(), toolResult.name());
            observedResponses.add(toolResult.responseData());
            exchange.verifyResponse().accept(toolResult.responseData());
            output = AssistantMessage.builder().content("Tool execution checked.").build();
        }
        calls++;
        return new ChatResponse(List.of(new Generation(output)));
    }

    @Override
    public Flux<ChatResponse> stream(Prompt prompt) {
        return Flux.defer(() -> Flux.just(call(prompt)));
    }

    void verifyComplete() {
        assertEquals(exchanges.size() * 2, calls, "Every requested tool must execute and return");
        assertEquals(exchanges.size(), observedResponses.size());
    }

    static void assertJsonContains(String actual, String... fragments) {
        DocAssertions.assertJsonContains(actual, fragments);
    }
}
