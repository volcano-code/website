import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.atomic.AtomicReference;
import java.util.function.BiFunction;

import com.alibaba.cloud.ai.graph.OverAllState;
import com.alibaba.cloud.ai.graph.RunnableConfig;
import com.alibaba.cloud.ai.graph.agent.node.AgentToolNode;
import com.alibaba.cloud.ai.graph.store.stores.MemoryStore;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.Timeout;
import org.springframework.ai.chat.messages.AssistantMessage;
import org.springframework.ai.chat.messages.Message;
import org.springframework.ai.chat.messages.ToolResponseMessage;
import org.springframework.ai.chat.model.ToolContext;
import org.springframework.ai.tool.ToolCallback;
import org.springframework.ai.tool.execution.DefaultToolExecutionExceptionProcessor;
import org.springframework.ai.tool.function.FunctionToolCallback;

import static com.alibaba.cloud.ai.graph.agent.tools.ToolContextConstants.*;
import static org.junit.jupiter.api.Assertions.*;

/** Executes the context-engineering code through real framework tools. */
@Timeout(30)
class ContextToolsDocsTest {
    @Test
    void statefulToolReceivesTheActualStateConfigAndStore() throws Exception {
        MemoryStore store = new MemoryStore();
        RunnableConfig config = RunnableConfig.builder().threadId("context-session")
                .addMetadata("user_context_key", "context-for-this-user").store(store).build();
        AtomicReference<ToolContext> observedContext = new AtomicReference<>();
        StatefulTool documentedTool = new StatefulTool();
        BiFunction<StatefulTool.Request, ToolContext, StatefulTool.Response> observer = (request, context) -> {
            // Observe the framework's context without constructing, inserting,
            // or replacing any entry. The documented implementation still runs.
            observedContext.set(context);
            return documentedTool.apply(request, context);
        };
        ToolCallback callback = FunctionToolCallback.builder("stateful", observer)
                .description("Run the documented state-reading tool")
                .inputType(StatefulTool.Request.class).build();
        OverAllState state = stateWithToolCall("stateful", "{\"query\":\"example\"}");

        Map<String, Object> result = node(callback).apply(state, config);

        ToolContext context = observedContext.get();
        assertNotNull(context, "AgentToolNode must execute the real callback");
        assertSame(state, context.getContext().get(AGENT_STATE_CONTEXT_KEY));
        RunnableConfig injected = (RunnableConfig) context.getContext().get(AGENT_CONFIG_CONTEXT_KEY);
        assertSame(config, injected);
        assertSame(store, injected.store());
        assertEquals("context-session", injected.threadId().orElseThrow());
        assertEquals("context-for-this-user", injected.metadata("user_context_key").orElseThrow());
        DocAssertions.assertJsonContains(responseData(result, "stateful"), "\"result\":\"处理结果\"");
    }

    @Test
    void modifyingToolReturnsItsStateUpdateToTheGraph() throws Exception {
        AtomicReference<ToolContext> observedContext = new AtomicReference<>();
        StateModifyingTool documentedTool = new StateModifyingTool();
        BiFunction<StateModifyingTool.Request, ToolContext, StateModifyingTool.Response> observer = (request, context) -> {
            observedContext.set(context);
            return documentedTool.apply(request, context);
        };
        ToolCallback callback = FunctionToolCallback.builder("modify_state", observer)
                .description("Run the documented state-writing tool")
                .inputType(StateModifyingTool.Request.class).build();

        Map<String, Object> result = node(callback).apply(
                stateWithToolCall("modify_state", "{\"data\":\"example\"}"),
                RunnableConfig.builder().threadId("state-update-session").build());

        assertNotNull(observedContext.get());
        assertInstanceOf(Map.class, observedContext.get().getContext().get(AGENT_STATE_FOR_UPDATE_CONTEXT_KEY));
        assertEquals("处理后的数据", result.get("processed_data"),
                "The actual tool node must return the update for the next graph node");
        DocAssertions.assertJsonContains(responseData(result, "modify_state"),
                "\"status\":\"数据已处理并保存到状态\"");
    }

    private static AgentToolNode node(ToolCallback callback) {
        return AgentToolNode.builder().agentName("documentation-verification")
                .toolCallbacks(List.of(callback)).enableActingLog(false)
                .toolExecutionExceptionProcessor(DefaultToolExecutionExceptionProcessor.builder()
                        .alwaysThrow(true).build())
                .build();
    }

    private static OverAllState stateWithToolCall(String name, String arguments) {
        AssistantMessage message = AssistantMessage.builder().content("")
                .toolCalls(List.of(new AssistantMessage.ToolCall("context-call", "function", name, arguments)))
                .build();
        Map<String, Object> initial = new HashMap<>();
        initial.put("messages", new ArrayList<Message>(List.of(message)));
        return new OverAllState(initial);
    }

    private static String responseData(Map<String, Object> result, String toolName) {
        ToolResponseMessage response = assertInstanceOf(ToolResponseMessage.class, result.get("messages"));
        assertEquals(1, response.getResponses().size());
        assertEquals(toolName, response.getResponses().get(0).name());
        assertEquals("context-call", response.getResponses().get(0).id());
        return response.getResponses().get(0).responseData();
    }
}
