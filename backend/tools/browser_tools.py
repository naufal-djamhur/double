BROWSER_TOOL_SCHEMAS = [
    {
        "name": "navigate",
        "description": "Navigate the browser to a URL",
        "parameters": {
            "type": "object",
            "properties": {"url": {"type": "string"}},
            "required": ["url"],
        },
    },
    {
        "name": "click",
        "description": "Click an element by CSS selector",
        "parameters": {
            "type": "object",
            "properties": {"selector": {"type": "string"}},
            "required": ["selector"],
        },
    },
    {
        "name": "type_text",
        "description": "Type text into an input field",
        "parameters": {
            "type": "object",
            "properties": {
                "selector": {"type": "string"},
                "text": {"type": "string"},
                "clear_first": {"type": "boolean", "default": True},
            },
            "required": ["selector", "text"],
        },
    },
    {
        "name": "scroll",
        "description": "Scroll the page",
        "parameters": {
            "type": "object",
            "properties": {
                "direction": {"type": "string", "enum": ["up", "down", "left", "right"]},
                "amount": {"type": "integer", "default": 500},
            },
            "required": ["direction"],
        },
    },
    {
        "name": "wait_for_selector",
        "description": "Wait for an element to appear on the page",
        "parameters": {
            "type": "object",
            "properties": {
                "selector": {"type": "string"},
                "timeout": {"type": "integer", "default": 10000},
            },
            "required": ["selector"],
        },
    },
    {
        "name": "hover",
        "description": "Hover over an element",
        "parameters": {
            "type": "object",
            "properties": {"selector": {"type": "string"}},
            "required": ["selector"],
        },
    },
    {
        "name": "select_option",
        "description": "Select a dropdown option by value or label",
        "parameters": {
            "type": "object",
            "properties": {
                "selector": {"type": "string"},
                "value": {"type": "string"},
            },
            "required": ["selector", "value"],
        },
    },
    {
        "name": "press_key",
        "description": "Press a keyboard key (Enter, Escape, Tab, etc.)",
        "parameters": {
            "type": "object",
            "properties": {"key": {"type": "string"}},
            "required": ["key"],
        },
    },
    {
        "name": "extract",
        "description": "Extract structured data from the current page matching a schema",
        "parameters": {
            "type": "object",
            "properties": {
                "prompt": {"type": "string", "description": "What to extract"},
                "schema": {"type": "object", "description": "JSON schema of the expected output"},
            },
            "required": ["prompt"],
        },
    },
    {
        "name": "screenshot",
        "description": "Capture a screenshot of the current page",
        "parameters": {"type": "object", "properties": {}},
    },
    {
        "name": "intercept_network",
        "description": "Capture XHR/fetch responses matching a URL pattern",
        "parameters": {
            "type": "object",
            "properties": {"pattern": {"type": "string"}},
            "required": ["pattern"],
        },
    },
    {
        "name": "evaluate_js",
        "description": "Execute JavaScript in the page context and return the result",
        "parameters": {
            "type": "object",
            "properties": {"code": {"type": "string"}},
            "required": ["code"],
        },
    },
    {
        "name": "get_page_state",
        "description": "Get current page URL, title, and visible text for observation",
        "parameters": {"type": "object", "properties": {}},
    },
    {
        "name": "go_back",
        "description": "Navigate to the previous page in browser history",
        "parameters": {"type": "object", "properties": {}},
    },
    {
        "name": "done",
        "description": "Signal that the task is complete and return the final result",
        "parameters": {
            "type": "object",
            "properties": {
                "result": {"description": "The final extracted data or output"},
                "reason": {"type": "string"},
            },
            "required": ["result"],
        },
    },
]
