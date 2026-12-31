import os
import subprocess
import sys

from inline_approval import verify_inline


def test_the_app_can_start_and_prints_help():
    """
    exit code 0

    usage: riktig-py [-h]
                     {rename,move-to-module-level,inline-variable,split-variable,convert-to-instance-method,remove-dead-assignment,return-from-each-branch,replace-parameter-with-value,introduce-parameter,remove-unused-returned-value,reorder-parameters,add-override-marker,add-type-annotation,change-type-annotation,unroll-loop,simplify-constant-condition,remove-unused-import,introduce-guard-clause,split-and-condition,join-nested-ifs,consolidate-duplicate-conditional-fragments,move-statement-into-branches,chain-exclusive-ifs,collapse-else-if,expand-else-if,introduce-empty-conditional,remove-empty-conditional,replace-condition-with-known-value,replace-duplicate-function,move-to-module,extract-object-from-arguments,inline-function,extract-iife,extract-method,extract-generator,extract-constant,extract-variable,make-method-static,move-static-member,change-comment,remove-comment,explain-refusal,mcp,skill,install,report-issue,doctor} ...

    Seriously safe refactorings for Python.

    positional arguments:
      {rename,move-to-module-level,inline-variable,split-variable,convert-to-instance-method,remove-dead-assignment,return-from-each-branch,replace-parameter-with-value,introduce-parameter,remove-unused-returned-value,reorder-parameters,add-override-marker,add-type-annotation,change-type-annotation,unroll-loop,simplify-constant-condition,remove-unused-import,introduce-guard-clause,split-and-condition,join-nested-ifs,consolidate-duplicate-conditional-fragments,move-statement-into-branches,chain-exclusive-ifs,collapse-else-if,expand-else-if,introduce-empty-conditional,remove-empty-conditional,replace-condition-with-known-value,replace-duplicate-function,move-to-module,extract-object-from-arguments,inline-function,extract-iife,extract-method,extract-generator,extract-constant,extract-variable,make-method-static,move-static-member,change-comment,remove-comment,explain-refusal,mcp,skill,install,report-issue,doctor}
        rename              rename a symbol and its references
        move-to-module-level
                            move a nested function that captures nothing to module
                            level [experimental]
        inline-variable     replace a variable that is assigned once with its
                            value [experimental]
        split-variable      give one assignment of a variable, and the reads that
                            only it reaches, a new name [experimental]
        convert-to-instance-method
                            make a module-level function a method of the class
                            whose self its calls pass [experimental]
        remove-dead-assignment
                            delete an assignment to a variable that is never read
                            [experimental]
        return-from-each-branch
                            return the value from each branch instead of assigning
                            a variable [experimental]
        replace-parameter-with-value
                            drop a parameter that every call passes the same
                            literal, assigning it in the body [experimental]
        introduce-parameter
                            turn an expression of a function into a parameter, and
                            pass it at every call [experimental]
        remove-unused-returned-value
                            stop returning a value that no caller reads
                            [experimental]
        reorder-parameters  change the order of a function's parameters and update
                            every call [experimental]
        add-override-marker
                            put @override on a method that certainly overrides one
                            of a base class, or on each such method of a class
                            [experimental]
        add-type-annotation
                            add the type you give to a parameter, a returned
                            value, a variable, or an attribute, where that changes
                            nothing [experimental]
        change-type-annotation
                            give a parameter, a returned value, a variable, or an
                            attribute another type than it has, where that changes
                            nothing [experimental]
        unroll-loop         replace a small for loop over literal values with a
                            copy of its body per value [experimental]
        simplify-constant-condition
                            replace an if or elif whose condition literals decide
                            with the branch that runs, or take True and False out
                            of it [experimental]
        remove-unused-import
                            delete an import of a name that nothing uses
                            [experimental]
        introduce-guard-clause
                            un-nest an if by leaving early [experimental]
        split-and-condition
                            split `if a and b:` into `if a:` with `if b:` inside
                            it [experimental]
        join-nested-ifs     join `if a:` whose body is only `if b:` into `if a and
                            b:` [experimental]
        consolidate-duplicate-conditional-fragments
                            move the statement that every branch of an if ends
                            with to after the if [experimental]
        move-statement-into-branches
                            move the statement after an if to the end of each
                            branch [experimental]
        chain-exclusive-ifs
                            join an if statement with the next one into an if/elif
                            chain when at most one can be true [experimental]
        collapse-else-if    turn `else:` that holds only an `if` into `elif`
                            [experimental]
        expand-else-if      turn `elif` into `else:` that holds an `if`
                            [experimental]
        introduce-empty-conditional
                            put `if CONDITION: pass` / `else: pass` before a
                            statement [experimental]
        remove-empty-conditional
                            delete an if whose branches hold only pass, or its
                            last clauses that do [experimental]
        replace-condition-with-known-value
                            write True or False for a condition that an if
                            statement around it already decided [experimental]
        replace-duplicate-function
                            call an identical function instead of the one at the
                            cursor, and delete it [experimental]
        move-to-module      move a module-level function to another module
                            [experimental]
        extract-object-from-arguments
                            group parameters of a function into a new frozen
                            dataclass [experimental]
        inline-function     replace a call of a function with its body
                            [experimental]
        extract-iife        Extract Non-capturing Lambda / IIFE: wrap a selection
                            in an immediately-invoked function
        extract-method      move a selection into a new function of the module,
                            and call it in its place
        extract-generator   move statements that yield into a nested generator
                            [experimental]
        extract-constant    move a literal to a new module-level constant, and use
                            its name in its place [experimental]
        extract-variable    assign an expression to a new variable just before its
                            statement [experimental]
        make-method-static  make a method of a closed class a @staticmethod that
                            takes its receiver as the first parameter
                            [experimental]
        move-static-member  move a @staticmethod or literal class attribute to
                            another closed class
        change-comment      replace a comment with another one, and prove that the
                            program stays the same [experimental]
        remove-comment      delete a comment, and prove that the program stays the
                            same [experimental]
        explain-refusal     say what a refusal or warning code means, and what to
                            do next
        mcp                 run an MCP server for AI agents on stdin and stdout
        skill               print the instructions for AI agents (SKILL.md)
        install             print instructions for an AI agent to install a
                            riktig-py skill; installs nothing itself
        report-issue        print a draft issue for a problem with riktig-py; it
                            sends nothing
        doctor              report whether riktig-py can refactor in a workspace;
                            it changes nothing

    options:
      -h, --help            show this help message and exit

    AI agents: run `riktig-py skill` before using this tool.
    """
    help_run = subprocess.run(
        [sys.executable, "-m", "riktigrefactor", "--help"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env={**os.environ, "COLUMNS": "80"},
    )
    # Before Python 3.13, argparse puts the last "..." of the usage on a line of its own.
    printed = help_run.stdout.replace("\n                 ...\n", " ...\n")
    if sys.version_info < (3, 10):
        printed = printed.replace("\noptional arguments:\n", "\noptions:\n")
    verify_inline(f"exit code {help_run.returncode}\n\n{printed}{help_run.stderr}")
