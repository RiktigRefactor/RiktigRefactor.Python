"""The names that classes of the standard library have, or look up on the objects of a subclass.

A class of the workspace that is based on one of these has its own methods and those of the base, so a method can be
renamed when neither name is in the table, in any supported version of Python: the program may run with another one than
the tool. A class that is not in the table may look for any name, as `ast.NodeVisitor` looks for `visit_Name`.
`tests/test_names_of_standard_bases.py` derives the table from the running Python; when a new version makes it fail, run it
with `RIKTIG_WRITE_EXPECTED=1` and read the difference.
"""

from __future__ import annotations

import functools

from riktigrefactor.standard_object import CLASS, StandardObject, builtin_class
from riktigrefactor.target_python import Target

EXCEPTIONS = "exceptions"
"""Every builtin exception: what one has, a handler may look for on another."""

NAMES_OF_STANDARD_BASES: dict[str, str] = {
    "abc.ABC": """
                 _abc_ _abc_cache _abc_caches_clear _abc_impl _abc_invalidation_counter _abc_negative_cache
        _abc_negative_cache_version _abc_registry _abc_registry_clear _dump_registry add clear items keys
        register startswith
        """,
    "builtins.bytes": """
                                   capitalize center count decode endswith expandtabs find fromhex hex index
        isalnum         isalpha         isascii         isdigit islower isspace istitle isupper join ljust lower
        lstrip         maketrans partition         removeprefix         removesuffix replace rfind rindex rjust
        rpartition         rsplit rstrip split splitlines         startswith strip         swapcase title
        translate upper zfill
        """,
    "builtins.dict": """
                                   clear copy fromkeys get items keys pop popitem setdefault update values
        """,
    "builtins.float": """
                                   as_integer_ratio conjugate from_number fromhex hex imag is_integer real
        """,
    "builtins.frozenset": """
                                   copy difference intersection isdisjoint issubset issuperset
        symmetric_difference union
        """,
    "builtins.int": """
                                   as_integer_ratio bit_count bit_length conjugate denominator from_bytes imag
        is_integer         numerator real         to_bytes
        """,
    "builtins.list": """
                                   append clear copy count extend index insert pop remove reverse sort
        """,
    "builtins.set": """
                                   add clear copy difference difference_update discard intersection
        intersection_update         isdisjoint         issubset         issuperset pop remove
        symmetric_difference         symmetric_difference_update union update
        """,
    "builtins.str": """
                                   capitalize casefold center count encode endswith expandtabs find format
        format_map         index         isalnum isalpha         isascii isdecimal isdigit isidentifier islower
        isnumeric         isprintable isspace         istitle isupper join ljust         lower lstrip maketrans
        partition         removeprefix removesuffix replace         rfind rindex rjust rpartition rsplit
        rstrip split         splitlines startswith strip swapcase title         translate upper zfill
        """,
    "builtins.tuple": """
                                   count index
        """,
    "collections.ChainMap": """
                 Mapping MutableMapping _MutableMapping__marker __marker _abc_ _abc_cache _abc_caches_clear
        _abc_impl         _abc_invalidation_counter _abc_negative_cache _abc_negative_cache_version
        _abc_registry         _abc_registry_clear _dump_registry add clear copy format fromkeys get items join
        keys maps new_child         parents pop popitem register setdefault startswith union update values
        """,
    "collections.Counter": """
                          Mapping _keep_positive clear copy elements format from_iterable fromkeys get items
        join keys         most_common         nlargest pop popitem setdefault subtract total update values
        """,
    "collections.OrderedDict": """
                          MutableMapping __hardroot __map __marker __root __update clear copy fromkeys get
        getsizeof         items key         keys move_to_end next pop popitem prev setdefault update values
        """,
    "collections.UserDict": """
                 MutableMapping _MutableMapping__marker __marker _abc_ _abc_cache _abc_caches_clear _abc_impl
        _abc_invalidation_counter _abc_negative_cache _abc_negative_cache_version _abc_registry
        _abc_registry_clear _dump_registry add clear copy data dict fromkeys get items keys pop popitem register
        setdefault startswith update values warn
        """,
    "collections.UserList": """
                 MutableSequence _UserList__cast __cast _abc_ _abc_cache _abc_caches_clear _abc_impl
        _abc_invalidation_counter _abc_negative_cache _abc_negative_cache_version _abc_registry
        _abc_registry_clear _dump_registry add append clear copy count data extend index insert items keys pop
        register remove reverse sort startswith update
        """,
    "collections.UserString": """
                 Sequence _abc_ _abc_cache _abc_caches_clear _abc_impl _abc_invalidation_counter
        _abc_negative_cache         _abc_negative_cache_version _abc_registry _abc_registry_clear _dump_registry
        add capitalize casefold         center clear count data encode endswith expandtabs find format
        format_map index isalnum isalpha isascii         isdecimal isdigit isidentifier islower isnumeric
        isprintable isspace istitle isupper items join keys         ljust lower lstrip maketrans maxsize
        partition register removeprefix removesuffix replace rfind rindex         rjust rpartition rsplit rstrip
        split splitlines startswith strict strip swapcase title translate upper         zfill
        """,
    "collections.abc.AsyncGenerator": """
                 _abc_ _abc_cache _abc_caches_clear _abc_impl _abc_invalidation_counter _abc_negative_cache
        _abc_negative_cache_version _abc_registry _abc_registry_clear _dump_registry _special aclose add asend
        athrow clear items keys register startswith with_traceback
        """,
    "collections.abc.AsyncIterable": """
                 _abc_ _abc_cache _abc_caches_clear _abc_impl _abc_invalidation_counter _abc_negative_cache
        _abc_negative_cache_version _abc_registry _abc_registry_clear _dump_registry add clear items keys
        register startswith
        """,
    "collections.abc.AsyncIterator": """
                 _abc_ _abc_cache _abc_caches_clear _abc_impl _abc_invalidation_counter _abc_negative_cache
        _abc_negative_cache_version _abc_registry _abc_registry_clear _dump_registry add clear items keys
        register startswith
        """,
    "collections.abc.Awaitable": """
                 _abc_ _abc_cache _abc_caches_clear _abc_impl _abc_invalidation_counter _abc_negative_cache
        _abc_negative_cache_version _abc_registry _abc_registry_clear _dump_registry add clear items keys
        register startswith
        """,
    "collections.abc.Buffer": """
                 _abc_ _abc_cache _abc_caches_clear _abc_impl _abc_invalidation_counter _abc_negative_cache
        _abc_negative_cache_version _abc_registry _abc_registry_clear _dump_registry add clear items keys
        register startswith
        """,
    "collections.abc.ByteString": """
                 ByteString _abc_ _abc_cache _abc_caches_clear _abc_impl _abc_invalidation_counter
        _abc_negative_cache         _abc_negative_cache_version _abc_registry _abc_registry_clear _deprecated
        _dump_registry         _removal_version add clear count index items keys register startswith
        """,
    "collections.abc.Callable": """
                 _abc_ _abc_cache _abc_caches_clear _abc_impl _abc_invalidation_counter _abc_negative_cache
        _abc_negative_cache_version _abc_registry _abc_registry_clear _dump_registry add clear items keys
        register startswith
        """,
    "collections.abc.Collection": """
                 _abc_ _abc_cache _abc_caches_clear _abc_impl _abc_invalidation_counter _abc_negative_cache
        _abc_negative_cache_version _abc_registry _abc_registry_clear _dump_registry add clear items keys
        register startswith
        """,
    "collections.abc.Container": """
                 _abc_ _abc_cache _abc_caches_clear _abc_impl _abc_invalidation_counter _abc_negative_cache
        _abc_negative_cache_version _abc_registry _abc_registry_clear _dump_registry add clear items keys
        register startswith
        """,
    "collections.abc.Coroutine": """
                 _abc_ _abc_cache _abc_caches_clear _abc_impl _abc_invalidation_counter _abc_negative_cache
        _abc_negative_cache_version _abc_registry _abc_registry_clear _dump_registry add clear close items keys
        register send startswith throw with_traceback
        """,
    "collections.abc.Generator": """
                 _abc_ _abc_cache _abc_caches_clear _abc_impl _abc_invalidation_counter _abc_negative_cache
        _abc_negative_cache_version _abc_registry _abc_registry_clear _dump_registry _special add clear close
        items keys register send startswith throw with_traceback
        """,
    "collections.abc.Hashable": """
                 _abc_ _abc_cache _abc_caches_clear _abc_impl _abc_invalidation_counter _abc_negative_cache
        _abc_negative_cache_version _abc_registry _abc_registry_clear _dump_registry add clear items keys
        register startswith
        """,
    "collections.abc.ItemsView": """
                 _abc_ _abc_cache _abc_caches_clear _abc_impl _abc_invalidation_counter _abc_negative_cache
        _abc_negative_cache_version _abc_registry _abc_registry_clear _dump_registry _from_iterable _hash
        _mapping add clear format isdisjoint items keys maxsize register startswith
        """,
    "collections.abc.Iterable": """
                 _abc_ _abc_cache _abc_caches_clear _abc_impl _abc_invalidation_counter _abc_negative_cache
        _abc_negative_cache_version _abc_registry _abc_registry_clear _dump_registry add clear items keys
        register startswith
        """,
    "collections.abc.Iterator": """
                 _abc_ _abc_cache _abc_caches_clear _abc_impl _abc_invalidation_counter _abc_negative_cache
        _abc_negative_cache_version _abc_registry _abc_registry_clear _dump_registry add clear items keys
        register startswith
        """,
    "collections.abc.KeysView": """
                 _abc_ _abc_cache _abc_caches_clear _abc_impl _abc_invalidation_counter _abc_negative_cache
        _abc_negative_cache_version _abc_registry _abc_registry_clear _dump_registry _from_iterable _hash
        _mapping add clear format isdisjoint items keys maxsize register startswith
        """,
    "collections.abc.Mapping": """
                 _abc_ _abc_cache _abc_caches_clear _abc_impl _abc_invalidation_counter _abc_negative_cache
        _abc_negative_cache_version _abc_registry _abc_registry_clear _dump_registry add clear get items keys
        register startswith values
        """,
    "collections.abc.MappingView": """
                 _abc_ _abc_cache _abc_caches_clear _abc_impl _abc_invalidation_counter _abc_negative_cache
        _abc_negative_cache_version _abc_registry _abc_registry_clear _dump_registry _mapping add clear format
        items keys register startswith
        """,
    "collections.abc.MutableMapping": """
                 _MutableMapping__marker __marker _abc_ _abc_cache _abc_caches_clear _abc_impl
        _abc_invalidation_counter         _abc_negative_cache _abc_negative_cache_version _abc_registry
        _abc_registry_clear _dump_registry add         clear get items keys pop popitem register setdefault
        startswith update values
        """,
    "collections.abc.MutableSequence": """
                 _abc_ _abc_cache _abc_caches_clear _abc_impl _abc_invalidation_counter _abc_negative_cache
        _abc_negative_cache_version _abc_registry _abc_registry_clear _dump_registry add append clear count
        extend index insert items keys pop register remove reverse startswith
        """,
    "collections.abc.MutableSet": """
                 _abc_ _abc_cache _abc_caches_clear _abc_impl _abc_invalidation_counter _abc_negative_cache
        _abc_negative_cache_version _abc_registry _abc_registry_clear _dump_registry _from_iterable _hash add
        clear discard isdisjoint items keys maxsize pop register remove startswith
        """,
    "collections.abc.Reversible": """
                 _abc_ _abc_cache _abc_caches_clear _abc_impl _abc_invalidation_counter _abc_negative_cache
        _abc_negative_cache_version _abc_registry _abc_registry_clear _dump_registry add clear items keys
        register startswith
        """,
    "collections.abc.Sequence": """
                 _abc_ _abc_cache _abc_caches_clear _abc_impl _abc_invalidation_counter _abc_negative_cache
        _abc_negative_cache_version _abc_registry _abc_registry_clear _dump_registry add clear count index items
        keys register startswith
        """,
    "collections.abc.Set": """
                 _abc_ _abc_cache _abc_caches_clear _abc_impl _abc_invalidation_counter _abc_negative_cache
        _abc_negative_cache_version _abc_registry _abc_registry_clear _dump_registry _from_iterable _hash add
        clear isdisjoint items keys maxsize register startswith
        """,
    "collections.abc.Sized": """
                 _abc_ _abc_cache _abc_caches_clear _abc_impl _abc_invalidation_counter _abc_negative_cache
        _abc_negative_cache_version _abc_registry _abc_registry_clear _dump_registry add clear items keys
        register startswith
        """,
    "collections.abc.ValuesView": """
                 _abc_ _abc_cache _abc_caches_clear _abc_impl _abc_invalidation_counter _abc_negative_cache
        _abc_negative_cache_version _abc_registry _abc_registry_clear _dump_registry _mapping add clear format
        items keys register startswith
        """,
    "collections.defaultdict": """
                          clear copy default_factory fromkeys get items keys pop popitem setdefault update
        values
        """,
    "collections.deque": """
                          append appendleft clear copy count extend extendleft index insert maxlen pop popleft
        remove         reverse         rotate
        """,
    "enum.Enum": """
                          CONFORM CONTINUOUS EJECT Enum EnumCheck EnumDict EnumMeta EnumType Flag FlagBoundary
        IntEnum         IntFlag         KEEP KEYWORD_ONLY NAMED_FLAGS POSITIONAL_ONLY POSITIONAL_OR_KEYWORD
        ReprEnum STRICT         StrEnum UNIQUE         VAR_POSITIONAL _ _add_alias_ _add_member_
        _add_value_alias_ _all_bits_ _attr_type         _auto_called         _auto_null _boundary_
        _break_on_call_reduce _check_for_existing_members         _check_for_existing_members_         _cls_name
        _cls_type _convert _convert_ _create_         _create_pseudo_member_ _dataclass_repr _decompose
        _dedent _del _find_data_repr_ _find_data_type         _find_data_type_ _find_new_ _flag_mask_
        _generate_next_value _generate_next_value_ _get         _get_mixins_ _get_value _getframe
        _getframemodulename         _hashable _hashable_values_ _high_bit         _ignore _ignore_ _inverted_
        _is_descriptor _is_dunder         _is_internal_class _is_private         _is_single_bit _is_sunder
        _iter_bits_lsb _iter_member_         _iter_member_by_def_         _iter_member_by_value_ _last_values
        _make_class_unpicklable _member_map_         _member_names         _member_names_ _member_type_
        _missing_ _name_ _new_member_ _numeric_repr_ _old_convert_         _order_         _power_of_two
        _reduce_ex_by_global_name _reduce_ex_by_name _repr_ _set _simple_enum         _singles_mask_
        _sort_order_ _test_simple_enum _unhashable_values_ _unhashable_values_map_ _use_args_
        _value2member_map_ _value_ _value_repr_ add append attr auto bin bit_count bit_length boundary checks
        clsname convert_class desc discard endswith enum f_globals fdel fget flag format fset get global_enum
        global_enum_repr global_flag_repr global_str isdigit items join keys lower member member_names module
        modules mro name names new_class_name nonmember pickle_by_enum_name pickle_by_global_name pop property
        qualname replace repr setdefault show_flag_values sort split start startswith type unique update value
        values verify warn with_traceback
        """,
    "enum.Flag": """
                          CONFORM CONTINUOUS EJECT Enum EnumCheck EnumDict EnumMeta EnumType Flag FlagBoundary
        IntEnum         IntFlag         KEEP KEYWORD_ONLY NAMED_FLAGS POSITIONAL_ONLY POSITIONAL_OR_KEYWORD
        ReprEnum STRICT         StrEnum UNIQUE         VAR_POSITIONAL _ _add_alias_ _add_member_
        _add_value_alias_ _all_bits_ _attr_type         _auto_called         _auto_null _boundary_
        _break_on_call_reduce _check_for_existing_members         _check_for_existing_members_         _cls_name
        _cls_type _convert _convert_ _create_         _create_pseudo_member_ _dataclass_repr _decompose
        _dedent _del _find_data_repr_ _find_data_type         _find_data_type_ _find_new_ _flag_mask_
        _generate_next_value _generate_next_value_ _get         _get_mixins_ _get_value _getframe
        _getframemodulename         _hashable _hashable_values_ _high_bit         _ignore _ignore_ _inverted_
        _is_descriptor _is_dunder         _is_internal_class _is_private         _is_single_bit _is_sunder
        _iter_bits_lsb _iter_member_         _iter_member_by_def_         _iter_member_by_value_ _last_values
        _make_class_unpicklable _member_map_         _member_names         _member_names_ _member_type_
        _missing_ _name_ _new_member_ _numeric_repr_ _old_convert_         _order_         _power_of_two
        _reduce_ex_by_global_name _reduce_ex_by_name _repr_ _set _simple_enum         _singles_mask_
        _sort_order_ _test_simple_enum _unhashable_values_ _unhashable_values_map_ _use_args_
        _value2member_map_ _value_ _value_repr_ add append attr auto bin bit_count bit_length boundary checks
        clsname convert_class desc discard endswith enum f_globals fdel fget flag format fset get global_enum
        global_enum_repr global_flag_repr global_str isdigit items join keys lower member member_names module
        modules mro name names new_class_name nonmember pickle_by_enum_name pickle_by_global_name pop property
        qualname replace repr setdefault show_flag_values sort split start startswith type unique update value
        values verify warn with_traceback
        """,
    "enum.IntEnum": """
                          CONFORM CONTINUOUS EJECT Enum EnumCheck EnumDict EnumMeta EnumType Flag FlagBoundary
        IntEnum         IntFlag         KEEP KEYWORD_ONLY NAMED_FLAGS POSITIONAL_ONLY POSITIONAL_OR_KEYWORD
        ReprEnum STRICT         StrEnum UNIQUE         VAR_POSITIONAL _ _add_alias_ _add_member_
        _add_value_alias_ _all_bits_ _attr_type         _auto_called         _auto_null _boundary_
        _break_on_call_reduce _check_for_existing_members         _check_for_existing_members_         _cls_name
        _cls_type _convert _convert_ _create_         _create_pseudo_member_ _dataclass_repr _decompose
        _dedent _del _find_data_repr_ _find_data_type         _find_data_type_ _find_new_ _flag_mask_
        _generate_next_value _generate_next_value_ _get         _get_mixins_ _get_value _getframe
        _getframemodulename         _hashable _hashable_values_ _high_bit         _ignore _ignore_ _inverted_
        _is_descriptor _is_dunder         _is_internal_class _is_private         _is_single_bit _is_sunder
        _iter_bits_lsb _iter_member_         _iter_member_by_def_         _iter_member_by_value_ _last_values
        _make_class_unpicklable _member_map_         _member_names         _member_names_ _member_type_
        _missing_ _name_ _new_member_ _numeric_repr_ _old_convert_         _order_         _power_of_two
        _reduce_ex_by_global_name _reduce_ex_by_name _repr_ _set _simple_enum         _singles_mask_
        _sort_order_ _test_simple_enum _unhashable_values_ _unhashable_values_map_ _use_args_
        _value2member_map_ _value_ _value_repr_ add append as_integer_ratio attr auto bin bit_count bit_length
        boundary checks clsname conjugate convert_class denominator desc discard endswith enum f_globals fdel
        fget flag format from_bytes fset get global_enum global_enum_repr global_flag_repr global_str imag
        is_integer isdigit items join keys lower member member_names module modules mro name names
        new_class_name nonmember numerator pickle_by_enum_name pickle_by_global_name pop property qualname real
        replace repr setdefault show_flag_values sort split start startswith to_bytes type unique update value
        values verify warn with_traceback
        """,
    "enum.IntFlag": """
                          CONFORM CONTINUOUS EJECT Enum EnumCheck EnumDict EnumMeta EnumType Flag FlagBoundary
        IntEnum         IntFlag         KEEP KEYWORD_ONLY NAMED_FLAGS POSITIONAL_ONLY POSITIONAL_OR_KEYWORD
        ReprEnum STRICT         StrEnum UNIQUE         VAR_POSITIONAL _ _add_alias_ _add_member_
        _add_value_alias_ _all_bits_ _attr_type         _auto_called         _auto_null _boundary_
        _break_on_call_reduce _check_for_existing_members         _check_for_existing_members_         _cls_name
        _cls_type _convert _convert_ _create_         _create_pseudo_member_ _dataclass_repr _decompose
        _dedent _del _find_data_repr_ _find_data_type         _find_data_type_ _find_new_ _flag_mask_
        _generate_next_value _generate_next_value_ _get         _get_mixins_ _get_value _getframe
        _getframemodulename         _hashable _hashable_values_ _high_bit         _ignore _ignore_ _inverted_
        _is_descriptor _is_dunder         _is_internal_class _is_private         _is_single_bit _is_sunder
        _iter_bits_lsb _iter_member_         _iter_member_by_def_         _iter_member_by_value_ _last_values
        _make_class_unpicklable _member_map_         _member_names         _member_names_ _member_type_
        _missing_ _name_ _new_member_ _numeric_repr_ _old_convert_         _order_         _power_of_two
        _reduce_ex_by_global_name _reduce_ex_by_name _repr_ _set _simple_enum         _singles_mask_
        _sort_order_ _test_simple_enum _unhashable_values_ _unhashable_values_map_ _use_args_
        _value2member_map_ _value_ _value_repr_ add append as_integer_ratio attr auto bin bit_count bit_length
        boundary checks clsname conjugate convert_class denominator desc discard endswith enum f_globals fdel
        fget flag format from_bytes fset get global_enum global_enum_repr global_flag_repr global_str imag
        is_integer isdigit items join keys lower member member_names module modules mro name names
        new_class_name nonmember numerator pickle_by_enum_name pickle_by_global_name pop property qualname real
        replace repr setdefault show_flag_values sort split start startswith to_bytes type unique update value
        values verify warn with_traceback
        """,
    "enum.StrEnum": """
                          CONFORM CONTINUOUS EJECT Enum EnumCheck EnumDict EnumMeta EnumType Flag FlagBoundary
        IntEnum         IntFlag         KEEP KEYWORD_ONLY NAMED_FLAGS POSITIONAL_ONLY POSITIONAL_OR_KEYWORD
        ReprEnum STRICT         StrEnum UNIQUE         VAR_POSITIONAL _ _add_alias_ _add_member_
        _add_value_alias_ _all_bits_ _attr_type         _auto_called         _auto_null _boundary_
        _break_on_call_reduce _check_for_existing_members         _check_for_existing_members_         _cls_name
        _cls_type _convert _convert_ _create_         _create_pseudo_member_ _dataclass_repr _decompose
        _dedent _del _find_data_repr_ _find_data_type         _find_data_type_ _find_new_ _flag_mask_
        _generate_next_value _generate_next_value_ _get         _get_mixins_ _get_value _getframe
        _getframemodulename         _hashable _hashable_values_ _high_bit         _ignore _ignore_ _inverted_
        _is_descriptor _is_dunder         _is_internal_class _is_private         _is_single_bit _is_sunder
        _iter_bits_lsb _iter_member_         _iter_member_by_def_         _iter_member_by_value_ _last_values
        _make_class_unpicklable _member_map_         _member_names         _member_names_ _member_type_
        _missing_ _name_ _new_member_ _numeric_repr_ _old_convert_         _order_         _power_of_two
        _reduce_ex_by_global_name _reduce_ex_by_name _repr_ _set _simple_enum         _singles_mask_
        _sort_order_ _test_simple_enum _unhashable_values_ _unhashable_values_map_ _use_args_
        _value2member_map_ _value_ _value_repr_ add append attr auto bin bit_count bit_length boundary
        capitalize casefold center checks clsname convert_class count desc discard encode endswith enum
        expandtabs f_globals fdel fget find flag format format_map fset get global_enum global_enum_repr
        global_flag_repr global_str index isalnum isalpha isascii isdecimal isdigit isidentifier islower
        isnumeric isprintable isspace istitle isupper items join keys ljust lower lstrip maketrans member
        member_names module modules mro name names new_class_name nonmember partition pickle_by_enum_name
        pickle_by_global_name pop property qualname removeprefix removesuffix replace repr rfind rindex rjust
        rpartition rsplit rstrip setdefault show_flag_values sort split splitlines start startswith strip
        swapcase title translate type unique update upper value values verify warn with_traceback zfill
        """,
    "exceptions": """
                          _metadata add_note args characters_written code derive encoding end end_lineno
        end_offset errno         exceptions filename filename2 lineno message msg name name_from obj object
        offset path         print_file_and_line reason split start strerror subgroup text value winerror
        with_traceback
        """,
    "threading.Thread": """
                          Context _after_fork _args _at_fork_reinit _bootstrap _bootstrap_inner _context
        _daemonic         _delete         _exc_info _handle _ident _initialized _invoke_excepthook _is_stopped
        _kwargs _name         _native_id         _os_thread_handle _reset_internal_locks _set_ident
        _set_native_id _set_os_name         _set_tstate_lock _started         _stderr _stop _target _tstate_lock
        _wait_for_tstate_lock acquire add         co_filename co_name copy_context         daemon discard
        dummy_threading exc_info f_code flags flush         getName ident initial isAlive isDaemon
        is_alive is_done is_set join locked modules name         native_id release run set setDaemon setName
        setprofile         setter settrace start started stderr         stopped tb_frame tb_lineno tb_next
        thread_inherit_context wait warn
        """,
    "typing.Generic": """
        ABCMeta Protocol _Protocol _abc_ _abc_cache _abc_generic_negative_cache
        _abc_generic_negative_cache_version _abc_invalidation_counter _abc_negative_cache
        _abc_negative_cache_version _abc_registry _dump_registry _eval_type _get_type_vars _getframe _gorg
        _has_type_var _is_protocol _subs_tree _tree_repr abc add append endswith extend f_globals functools
        items join keys register setter startswith update
        """,
    "typing.NamedTuple": """
                 FORWARDREF Format NamedTuple OrderedDict STRING _asdict _field_defaults _field_types _fields
        _fields_defaults _make _replace _root _source add_note annotate append call_annotate_function count
        fields format get get_annotate_from_class_namespace index items join keys pop s typename values warn
        """,
    "typing.Protocol": """
        ABCMeta Mapping Protocol _Protocol _abc_ _abc_cache _abc_caches_clear _abc_generic_negative_cache
        _abc_generic_negative_cache_version _abc_impl _abc_invalidation_counter _abc_negative_cache
        _abc_negative_cache_version _abc_registry _abc_registry_clear _dump_registry _eval_type
        _get_protocol_attrs _get_type_vars _getframe _gorg _has_type_var _is_protocol _is_runtime_protocol
        _proto_hook _subs_tree _tree_repr abc add append clear endswith extend f_globals functools get items
        join keys register setter startswith update warn
        """,
    "unittest.IsolatedAsyncioTestCase": """
                 ArgumentParser CancelledError ChainMap Counter E ERROR F FAIL FAILED Formatter FunctionTestCase
        FunctionType GenericAlias Handler IGNORECASE INFO IsolatedAsyncioTestCase LOGGING_FORMAT Logger Mismatch
        ModuleSkipped ModuleType N OK Queue Runner SIGINT SIG_DFL SIG_IGN SUPPRESS SkipTest StringIO TestCase
        TestLoader TestResult TestSuite TextTestResult TextTestRunner TracebackException WeakKeyDictionary
        _LoggingWatcher __unittest _addClassOrModuleLevelException _addDuration _addError _addExpectedFailure
        _addSkip _addUnexpectedSuccess _assertNotWarns _asyncioCallsQueue _asyncioCallsTask _asyncioLoopRunner
        _asyncioRunner _asyncioTestContext _asyncioTestLoop _baseAssertEqual _base_type _base_type_str
        _callAsync _callCleanup _callMaybeAsync _callSetUp _callTearDown _callTestMethod _call_if_exists
        _classSetupFailed _class_cleanups _clean_tracebacks _cleanup _cleanups _common_prefix
        _common_shorten_repr _convert_name _convert_names _convert_select_pattern _count_diff_all_purpose
        _count_diff_hashable _count_relevant_tb_levels _createClassOrModuleLevelException _dedupe_sorted
        _deprecate _description _diffThreshold _discovery_parser _do_discovery _enter_context
        _exc_info_to_string _exception _feedErrorsToResult _find_test_path _find_tests _formatMessage
        _getAssertEqualityFunc _getDiscoveryArgParser _getMainArgParser _getParentArgParser
        _get_directory_containing_module _get_module_from_name _get_name_from_path _get_previous_module
        _handleClassSetUp _handleModuleFixture _handleModuleTearDown _id _initArgParsers _is_relevant_tb_level
        _is_subtype _isnotsuite _jython_aware_splitext _loading_packages _main_parser _makeLoader _makeResult
        _make_failed_import_test _make_failed_load_tests _make_failed_test _make_skipped_test _match_path
        _message _mirrorOutput _moduleSetUpFailed _nameToLevel _newline _ordered_count _original_stderr
        _original_stdout _outcome _previousTestClass _printDurations _print_help _raiseFailure
        _removeTestAtIndex _remove_unittest_tb_frames _removed_tests _restoreStdout _setUpFunc _setupAsyncioLoop
        _setupAsyncioRunner _setupStdout _shorten _splitext _stderr_buffer _stdout_buffer _subDescription
        _subtest _tail_type_check _tearDownAsyncioLoop _tearDownAsyncioRunner _tearDownFunc
        _tearDownPreviousClass _testFunc _testMethodDoc _testMethodName _testRunEntered _tests _theme
        _top_level_dir _truncateMessage _type_equality_funcs _write_status abspath add addAsyncCleanup
        addClassCleanup addCleanup addDuration addError addExpectedFailure addFailure addModuleCleanup addSkip
        addSubTest addSuccess addTest addTests addTypeEqualityFunc addUnexpectedSuccess add_argument all_tasks
        always append argv assertAlmostEqual assertAlmostEquals assertCountEqual assertDictContainsSubset
        assertDictEqual assertEndsWith assertEqual assertEquals assertFalse assertGreater assertGreaterEqual
        assertHasAttr assertIn assertIs assertIsInstance assertIsNone assertIsNot assertIsNotNone
        assertIsSubclass assertLess assertLessEqual assertListEqual assertLogs assertMultiLineEqual assertNoLogs
        assertNotAlmostEqual assertNotAlmostEquals assertNotEndsWith assertNotEqual assertNotEquals
        assertNotHasAttr assertNotIn assertNotIsInstance assertNotIsSubclass assertNotRegex
        assertNotRegexpMatches assertNotStartsWith assertRaises assertRaisesRegex assertRaisesRegexp assertRegex
        assertRegexpMatches assertSequenceEqual assertSetEqual assertStartsWith assertTrue assertTupleEqual
        assertWarns assertWarnsRegex assert_ asyncSetUp asyncTearDown basename buffer builtin_module_names
        call_exception_handler called cancel cancelled capitalize catch_warnings catchbreak category clear
        clear_frames close cmp_to_key collectedDurations compile contextmanager copy_context count
        countTestCases createTests create_future create_task debug decorator default defaultTest
        defaultTestLoader defaultTestResult default_handler default_int_handler deprecated_func description
        descriptions difference dirname discard discover doClassCleanups doCleanups doModuleCleanups dots
        durations emit end endswith enterAsyncContext enterClassContext enterContext enterModuleContext epilog
        errors exc_info exception exceptions exit expected expectedFailure expectedFailures expected_regex
        expecting_failure extend f_globals fail failIf failIfAlmostEqual failIfEqual failUnless
        failUnlessAlmostEqual failUnlessEqual failUnlessRaises fail_info failfast failureException failures
        filename filterwarnings findTestCases flush format format_exc format_help formatter function gather get
        getDescription getLevelName getLogger getTestCaseNames get_loop getcwd getsignal getvalue handle
        handlers id inner insert installHandler isTestMethod isabs isabstract isawaitable iscoroutine
        iscoroutinefunction isdir isfile items join keys level lineno listdir loadTestsFromModule
        loadTestsFromName loadTestsFromNames loadTestsFromTestCase load_tests loader logger logger_name
        longMessage loop_factory lower main makeSuite maps match maxDiff message module modules msg name
        namedtuple ndiff new_child new_event_loop no_logs normpath obj_name ok old_handlers old_level
        old_propagate original_handler output params pardir parseArgs parse_args passed path pattern
        perf_counter pformat pop printErrorList printErrors print_help prog progName propagate put_nowait
        pytestmark realpath records registerResult relpath remove removeHandler removeResult replace reset
        result result_supports_subtests resultclass run runTest runTests run_until_complete s safe_repr search
        seek sep separator1 separator2 sequence setFormatter setLevel setUp setUpClass setUpModule set_debug
        set_event_loop set_exception set_result setdefault setup setup_class setup_method shortDescription
        shouldIncludeMethod shouldStop showAll shutdown_asyncgens shutdown_default_executor signal simplefilter
        skip skipIf skipTest skipUnless skip_wrapper skipped sort sortTestMethodsUsing sorted_list_difference
        source split splitext splitlines start startTest startTestRun startswith stderr stdout stop stopTest
        stopTestRun store_const store_true strclass stream strip subTest submodule_search_locations success
        suite suiteClass task task_done tb_frame tb_locals tb_next tearDown tearDownClass tearDownModule
        tearDown_exceptions teardown teardown_class teardown_method test testFailure testLoader testMethodPrefix
        testNamePatterns testNames testPartExecutor testRunner testSkipped test_case tests testsRun
        three_way_cmp time top truncate u unexpectedSuccesses unittest unorderable_list_difference usageExit
        use_load_tests values verbosity warn warn_explicit warning warnings warnings_manager warnoptions
        wasSuccessful watcher with_traceback wraps write writeln x
        """,
    "unittest.TestCase": """
                 ArgumentParser CancelledError ChainMap Counter E ERROR F FAIL FAILED Formatter FunctionTestCase
        FunctionType GenericAlias Handler IGNORECASE INFO IsolatedAsyncioTestCase LOGGING_FORMAT Logger Mismatch
        ModuleSkipped ModuleType N OK Queue Runner SIGINT SIG_DFL SIG_IGN SUPPRESS SkipTest StringIO TestCase
        TestLoader TestResult TestSuite TextTestResult TextTestRunner TracebackException WeakKeyDictionary
        _LoggingWatcher __unittest _addClassOrModuleLevelException _addDuration _addError _addExpectedFailure
        _addSkip _addUnexpectedSuccess _assertNotWarns _asyncioCallsQueue _asyncioCallsTask _asyncioLoopRunner
        _asyncioRunner _asyncioTestContext _asyncioTestLoop _baseAssertEqual _base_type _base_type_str
        _callAsync _callCleanup _callMaybeAsync _callSetUp _callTearDown _callTestMethod _call_if_exists
        _classSetupFailed _class_cleanups _clean_tracebacks _cleanup _cleanups _common_prefix
        _common_shorten_repr _convert_name _convert_names _convert_select_pattern _count_diff_all_purpose
        _count_diff_hashable _count_relevant_tb_levels _createClassOrModuleLevelException _dedupe_sorted
        _deprecate _description _diffThreshold _discovery_parser _do_discovery _enter_context
        _exc_info_to_string _exception _feedErrorsToResult _find_test_path _find_tests _formatMessage
        _getAssertEqualityFunc _getDiscoveryArgParser _getMainArgParser _getParentArgParser
        _get_directory_containing_module _get_module_from_name _get_name_from_path _get_previous_module
        _handleClassSetUp _handleModuleFixture _handleModuleTearDown _id _initArgParsers _is_relevant_tb_level
        _is_subtype _isnotsuite _jython_aware_splitext _loading_packages _main_parser _makeLoader _makeResult
        _make_failed_import_test _make_failed_load_tests _make_failed_test _make_skipped_test _match_path
        _message _mirrorOutput _moduleSetUpFailed _nameToLevel _newline _ordered_count _original_stderr
        _original_stdout _outcome _previousTestClass _printDurations _print_help _raiseFailure
        _removeTestAtIndex _remove_unittest_tb_frames _removed_tests _restoreStdout _setUpFunc _setupAsyncioLoop
        _setupAsyncioRunner _setupStdout _shorten _splitext _stderr_buffer _stdout_buffer _subDescription
        _subtest _tail_type_check _tearDownAsyncioLoop _tearDownAsyncioRunner _tearDownFunc
        _tearDownPreviousClass _testFunc _testMethodDoc _testMethodName _testRunEntered _tests _theme
        _top_level_dir _truncateMessage _type_equality_funcs _write_status abspath add addAsyncCleanup
        addClassCleanup addCleanup addDuration addError addExpectedFailure addFailure addModuleCleanup addSkip
        addSubTest addSuccess addTest addTests addTypeEqualityFunc addUnexpectedSuccess add_argument all_tasks
        always append argv assertAlmostEqual assertAlmostEquals assertCountEqual assertDictContainsSubset
        assertDictEqual assertEndsWith assertEqual assertEquals assertFalse assertGreater assertGreaterEqual
        assertHasAttr assertIn assertIs assertIsInstance assertIsNone assertIsNot assertIsNotNone
        assertIsSubclass assertLess assertLessEqual assertListEqual assertLogs assertMultiLineEqual assertNoLogs
        assertNotAlmostEqual assertNotAlmostEquals assertNotEndsWith assertNotEqual assertNotEquals
        assertNotHasAttr assertNotIn assertNotIsInstance assertNotIsSubclass assertNotRegex
        assertNotRegexpMatches assertNotStartsWith assertRaises assertRaisesRegex assertRaisesRegexp assertRegex
        assertRegexpMatches assertSequenceEqual assertSetEqual assertStartsWith assertTrue assertTupleEqual
        assertWarns assertWarnsRegex assert_ asyncSetUp asyncTearDown basename buffer builtin_module_names
        call_exception_handler called cancel cancelled capitalize catch_warnings catchbreak category clear
        clear_frames close cmp_to_key collectedDurations compile contextmanager copy_context count
        countTestCases createTests create_future create_task debug decorator default defaultTest
        defaultTestLoader defaultTestResult default_handler default_int_handler deprecated_func description
        descriptions difference dirname discard discover doClassCleanups doCleanups doModuleCleanups dots
        durations emit end endswith enterAsyncContext enterClassContext enterContext enterModuleContext epilog
        errors exc_info exception exceptions exit expected expectedFailure expectedFailures expected_regex
        expecting_failure extend f_globals fail failIf failIfAlmostEqual failIfEqual failUnless
        failUnlessAlmostEqual failUnlessEqual failUnlessRaises fail_info failfast failureException failures
        filename filterwarnings findTestCases flush format format_exc format_help formatter function gather get
        getDescription getLevelName getLogger getTestCaseNames get_loop getcwd getsignal getvalue handle
        handlers id inner insert installHandler isTestMethod isabs isabstract isawaitable iscoroutine
        iscoroutinefunction isdir isfile items join keys level lineno listdir loadTestsFromModule
        loadTestsFromName loadTestsFromNames loadTestsFromTestCase load_tests loader logger logger_name
        longMessage loop_factory lower main makeSuite maps match maxDiff message module modules msg name
        namedtuple ndiff new_child new_event_loop no_logs normpath obj_name ok old_handlers old_level
        old_propagate original_handler output params pardir parseArgs parse_args passed path pattern
        perf_counter pformat pop printErrorList printErrors print_help prog progName propagate put_nowait
        pytestmark realpath records registerResult relpath remove removeHandler removeResult replace reset
        result result_supports_subtests resultclass run runTest runTests run_until_complete s safe_repr search
        seek sep separator1 separator2 sequence setFormatter setLevel setUp setUpClass setUpModule set_debug
        set_event_loop set_exception set_result setdefault setup setup_class setup_method shortDescription
        shouldIncludeMethod shouldStop showAll shutdown_asyncgens shutdown_default_executor signal simplefilter
        skip skipIf skipTest skipUnless skip_wrapper skipped sort sortTestMethodsUsing sorted_list_difference
        source split splitext splitlines start startTest startTestRun startswith stderr stdout stop stopTest
        stopTestRun store_const store_true strclass stream strip subTest submodule_search_locations success
        suite suiteClass task task_done tb_frame tb_locals tb_next tearDown tearDownClass tearDownModule
        tearDown_exceptions teardown teardown_class teardown_method test testFailure testLoader testMethodPrefix
        testNamePatterns testNames testPartExecutor testRunner testSkipped test_case tests testsRun
        three_way_cmp time top truncate u unexpectedSuccesses unittest unorderable_list_difference usageExit
        use_load_tests values verbosity warn warn_explicit warning warnings warnings_manager warnoptions
        wasSuccessful watcher with_traceback wraps write writeln x
        """,
}


_BASE_EXCEPTION = builtin_class("BaseException")
_ENUM = StandardObject("enum", "Enum", "Enum", CLASS)
_TEST_CASE = StandardObject("unittest.case", "TestCase", "TestCase", CLASS)


def is_exception(target: Target, base: StandardObject) -> bool:
    return (
        base.is_class
        and target.is_subclass(base, _BASE_EXCEPTION)
        and base.module == "builtins"
    )


def is_enumeration(target: Target, base: StandardObject) -> bool:
    return base.is_class and target.is_subclass(base, _ENUM)


@functools.lru_cache(maxsize=None)
def _names_by_base(target: Target) -> dict[StandardObject, str]:
    """The names, by the class itself, which can have several names, as `typing.Mapping` and `collections.abc.Mapping`."""
    found = {}
    for path, names in NAMES_OF_STANDARD_BASES.items():
        module, _, name = path.rpartition(".")
        if path != EXCEPTIONS:
            base = target.standard_object(module, name)
            if base is not None:
                found[base] = names
    return found


def names_of_standard_base(
    target: Target, base: StandardObject | None
) -> frozenset[str] | None:
    """None when the class is not known to look for no other names."""
    if base is None:
        return None
    names: str | None
    if is_exception(target, base):
        names = NAMES_OF_STANDARD_BASES[EXCEPTIONS]
    else:
        origin = target.generic_origin_of(base)  # of `typing.Dict`
        names = _names_by_base(target).get(origin or base)
    return (
        None
        if names is None
        else frozenset(names.split()).union(target.listed_names(base))
    )


WORDS_THAT_CHANGE_WHAT_UNITTEST_FINDS = {
    "findTestCases",
    "getTestCaseNames",
    "makeSuite",
    "testMethodPrefix",
}


def is_test_case(target: Target, base: StandardObject) -> bool:
    return base.is_class and target.is_subclass(base, _TEST_CASE)


def may_be_used_by_standard_base(
    target: Target, base: StandardObject, name: str
) -> bool:
    names = names_of_standard_base(target, base)
    return (
        names is None
        or name in names
        or (
            is_enumeration(target, base) and name.startswith("_") and name.endswith("_")
        )
        or (is_test_case(target, base) and name.startswith("test"))
    )
