"""The refusal and warning codes of Rename; refusal-codes.md is the source of truth."""


class RenameRefusalCodes:
    NOT_RENAMEABLE = "not-renameable"
    ATTRIBUTE_NOT_SUPPORTED = "attribute-not-supported"
    INVALID_IDENTIFIER = "invalid-identifier"
    RUNTIME_PROTOCOL_NAME = "runtime-protocol-name"
    PRIVATE_NAME = "private-name"
    BINDING_WOULD_CHANGE = "binding-would-change"
    DYNAMIC_ACCESS_POSSIBLE = "dynamic-access-possible"
    KEYWORD_CALLEE_UNKNOWN = "keyword-callee-unknown"
    PARAMETER_KEYWORD_USE_POSSIBLE = "parameter-keyword-use-possible"
    DUNDER_ALL_NOT_ANALYZABLE = "dunder-all-not-analyzable"
    STRING_NAMES_SYMBOL = "string-names-symbol"
    NAME_IN_A_STUB = "name-in-a-stub"
    SYNTAX_NOT_SUPPORTED = "syntax-not-supported"


STRING_MATCHES_NAME_WARNING = "string-matches-name"
DYNAMIC_ACCESS_WARNING = "dynamic-access"
OPEN_CLASS_WARNING = "open-class"
