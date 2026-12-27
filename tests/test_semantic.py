"""
test_semantic.py - Step 4: the semantic analyzer (Phase 3).

Run from the ClassLang folder:  python -m unittest discover tests -v
"""

import os
import random
import unittest

from compiler.errors import ErrorHandler
from compiler.lexer import Lexer
from compiler.ll1 import LL1Parser
from compiler.lr import LRParser, classlang_tables
from compiler.parser import Parser
from compiler.semantic import SDT_RULES, SemanticAnalyzer, attribute_text, expr_text
from compiler.ast_nodes import Output, VarDecl

PROJECT_FOLDER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAMPLES_FOLDER = os.path.join(PROJECT_FOLDER, "samples")


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def samples():
    """(name, source) of every sample program."""
    return [(name, read(os.path.join(SAMPLES_FOLDER, name)))
            for name in sorted(os.listdir(SAMPLES_FOLDER))]


def analyze(source):
    """Run the tokenizer, the parser and the semantic analyzer."""
    errors = ErrorHandler(source)
    tree = Parser(errors).run(Lexer(errors).run(source))
    return SemanticAnalyzer(errors).run(tree), tree


def lecture(*lines):
    """A program whose lecture holds these lines."""
    return "marks lecture<> [\n" + "\n".join("    " + line for line in lines) + "\n    answer 0$\n]"


class SemanticTest(unittest.TestCase):
    """Helpers shared by the tests below."""

    def errors_of(self, source):
        result, _ = analyze(source)
        self.assertFalse(result.skipped, "the program has lexical or syntax errors")
        return [m.message for m in result.errors]

    def warnings_of(self, source):
        result, _ = analyze(source)
        self.assertFalse(result.skipped, "the program has lexical or syntax errors")
        return [m.message for m in result.warnings]

    def assertOneError(self, source, text):
        """The program gives exactly one semantic error, and it contains text."""
        errors = self.errors_of(source)
        self.assertEqual(len(errors), 1, errors)
        self.assertIn(text, errors[0])

    def assertWarning(self, source, text):
        """The program gives no error and a warning that contains text."""
        self.assertEqual(self.errors_of(source), [])
        self.assertTrue(any(text in w for w in self.warnings_of(source)), self.warnings_of(source))


class TestSamples(SemanticTest):
    def test_every_sample_passes(self):
        for name, source in samples():
            result, _ = analyze(source)
            self.assertFalse(result.skipped, name)
            self.assertEqual(result.messages, [], name)

    def test_skipped_after_syntax_errors(self):
        result, _ = analyze(read(os.path.join(PROJECT_FOLDER, "broken.txt")))
        self.assertTrue(result.skipped)
        self.assertEqual(result.messages, [])

    def test_factorial_sample_passes_every_parser(self):
        source = read(os.path.join(SAMPLES_FOLDER, "10_factorial.txt"))
        tokens = Lexer(ErrorHandler(source)).run(source)
        self.assertTrue(LL1Parser(ErrorHandler(source)).run(tokens).accepted)
        tables = classlang_tables()
        for method in ("SLR(1)", "CLR(1)", "LALR(1)"):
            self.assertTrue(LRParser(ErrorHandler(source), tables[method]).run(tokens).accepted, method)

    def test_broken_semantic_gives_one_message_per_marked_line(self):
        source = read(os.path.join(PROJECT_FOLDER, "broken_semantic.txt"))
        result, _ = analyze(source)
        lines = source.split("\n")
        marked = [n for n, line in enumerate(lines, 1) if "@ error" in line or "@ warning" in line]
        reported = sorted(m.line for m in result.messages)
        self.assertEqual(reported, marked)
        for message in result.messages:            # an error on an "error:" line, and so on
            word = "warning" if message.is_warning else "error"
            self.assertIn("@ " + word, lines[message.line - 1])


class TestErrors(SemanticTest):
    """One test for each semantic error of the spec."""

    def test_not_declared_with_suggestion(self):
        self.assertOneError(lecture("marks score := 1$", "announce scor$"),
                            "Student `scor` is not enrolled! Declare it first, like "
                            "`marks scor := 0$`. Did you mean `score`?")

    def test_declared_twice(self):
        self.assertOneError(lecture("marks x := 1$", "marks x := 2$", "announce x$"),
                            "already declared on line 2")

    def test_declared_again_in_inner_block(self):
        self.assertOneError(lecture("marks x := 1$", "test present [", "    marks x := 2$",
                                    "    announce x$", "]"),
                            "cannot be declared again in an inner block")

    def test_used_outside_its_block(self):
        self.assertOneError(lecture("test present [", "    marks x := 1$", "    announce x$", "]",
                                    "announce x$"),
                            "cannot be used outside that block")

    def test_builtin_name_reused(self):
        self.assertOneError(lecture("marks length := 1$", "announce length$"),
                            "`length` is a built-in function")

    def test_changing_a_constant(self):
        self.assertOneError(lecture("rule marks PASS := 50$", "PASS := 60$"),
                            "Rules are rules! `PASS` cannot be changed")

    def test_changing_the_roll_counter(self):
        self.assertOneError(lecture("roll i from 1 to 3 [", "    i := 2$", "]"), "roll counter")

    def test_wrong_type(self):
        self.assertOneError(lecture("marks x := `hi`$", "announce x$"),
                            "Wrong seat! `x` is marks, but you gave it text")

    def test_decimal_accepts_marks_but_not_the_other_way(self):
        self.assertEqual(self.errors_of(lecture("decimal d := 3$", "announce d$")), [])
        self.assertOneError(lecture("marks m := 3.5$", "announce m$"), "is marks, but you gave it decimal")

    def test_maths_on_text(self):
        self.assertOneError(lecture("announce `a` ++ 1$"), "No maths on text!")

    def test_ordering_text(self):
        self.assertOneError(lecture("announce `a` ?< `b`$"), "Text cannot be put in order")

    def test_increment_on_a_non_number(self):
        self.assertOneError(lecture("text t := `a`$", "t+++$"), "works only on marks or decimal")
        self.assertOneError(lecture("status s := present$", "promote s$"), "works only on marks or decimal")

    def test_admit_on_a_fixed_array(self):
        self.assertOneError(lecture("marks s(5)$", "admit<s : 1>$"), "is a fixed array of 5")

    def test_empty_variable_used(self):
        self.assertOneError(lecture("marks x$", "announce x ++ 1$"),
                            "`x` is empty! Give it a value before you use it")

    def test_wrong_return_type(self):
        self.assertOneError("text f<> [\n    answer 1$\n]\n" + lecture("announce f<>$"),
                            "`f` must answer text, but this is marks")

    def test_missing_answer(self):
        self.assertOneError("marks grade2<marks n> [\n    test n ?> 1 [ answer 1$ ]\n]\n"
                            + lecture("announce grade2<5>$"),
                            "`grade2` does not answer on every path")

    def test_wrong_number_of_inputs(self):
        self.assertOneError("marks add<marks a : marks b> [\n    answer a ++ b$\n]\n"
                            + lecture("announce add<1>$"), "needs 2 inputs, but got 1")

    def test_wrong_input_type(self):
        self.assertOneError("marks twice<marks a> [\n    answer a ** 2$\n]\n"
                            + lecture("announce twice<`x`>$"), "Input 1 of `twice` is marks")

    def test_break_outside_a_loop(self):
        self.assertOneError(lecture("break$"), "`break` works only inside a loop")
        self.assertOneError(lecture("skip$"), "`skip` works only inside a loop")

    def test_roll_by_zero(self):
        self.assertOneError(lecture("roll i from 1 to 5 by 0 [", "    announce i$", "]"),
                            "The step cannot be 0")

    def test_condition_not_status(self):
        self.assertOneError(lecture("test 5 [", "    announce 1$", "]"),
                            "condition must be present or absent (status)")
        self.assertOneError(lecture("study 1 ++ 1 [", "    break$", "]"), "condition must be present")

    def test_free_function_inside_an_expression(self):
        self.assertOneError("free hi<> [\n    announce 1$\n]\n" + lecture("announce hi<>$"),
                            "is free and gives nothing back")

    def test_duplicate_quiz_option(self):
        self.assertOneError(lecture("marks d := 1$", "quiz d [", "    option 1 => [ announce 1$ ]",
                                    "    option 2 : 1 => [ announce 2$ ]", "]"),
                            "Option 1 is already used in this quiz (line 4)")

    def test_quiz_option_of_the_wrong_type(self):
        self.assertOneError(lecture("marks d := 1$", "quiz d [", "    option `one` => [ announce 1$ ]", "]"),
                            "the quiz checks marks")

    def test_divide_by_constant_zero(self):
        self.assertOneError(lecture("announce 5 // 0$"), "Cannot divide by zero")
        self.assertOneError(lecture("announce 5 // <2 -- 2>$"), "Cannot divide by zero")   # folded

    def test_constant_index_outside_a_fixed_array(self):
        self.assertOneError(lecture("marks s(5)$", "announce s(5)$"),
                            "Roll number 5 is not in this array (size 5, last is 4)")

    def test_fixed_array_of_size_zero(self):
        self.assertOneError(lecture("marks s(0)$", "announce length<s>$"),
                            "An array needs at least 1 seat. Use a list like `marks s()$` for an empty one")
        self.assertEqual(self.errors_of(lecture("marks s()$", "announce length<s>$")), [])

    def test_quiz_on_status(self):
        # one error for the quiz, none for its options
        self.assertOneError(lecture("status ok := present$", "quiz ok [",
                                    "    option 1 => [ announce 1$ ]", "]"),
                            "A quiz needs marks, decimal or text, but this is status")

    def test_negative_power_of_marks(self):
        self.assertOneError(lecture("announce 2 ^^ --1$"),
                            "A negative power gives a decimal. Write the base as decimal, like `2.0 ^^ --1`")
        self.assertEqual(self.errors_of(lecture("announce 2.0 ^^ --1$")), [])
        self.assertEqual(self.errors_of(lecture("marks n := ask$", "announce 2 ^^ n$")), [])  # runtime

    def test_index_must_be_marks(self):
        self.assertOneError(lecture("marks s() := (1 : 2)$", "announce s(1.5)$"), "A roll number must be marks")

    def test_answer_in_a_free_function(self):
        self.assertOneError("free hi<> [\n    answer 1$\n]\n" + lecture("hi<>$"), "use `answer$`")


class TestWarnings(SemanticTest):
    def test_variable_never_used(self):
        self.assertWarning(lecture("marks x := 1$"), "`x` is declared but never used")

    def test_parameter_never_used(self):
        self.assertWarning("marks f<marks a : marks b> [\n    answer a$\n]\n" + lecture("announce f<1 : 2>$"),
                           "Parameter `b` of `f` is never used")

    def test_function_never_called(self):
        self.assertWarning("free hi<> [\n    announce 1$\n]\n" + lecture(), "Function `hi` is never called")

    def test_endless_study(self):
        self.assertWarning(lecture("study present [", "    announce 1$", "]"), "never ends")
        self.assertEqual(self.warnings_of(lecture("study present [", "    break$", "]")), [])

    def test_code_after_answer(self):
        self.assertWarning("marks f<> [\n    answer 1$\n    announce 2$\n]\n" + lecture("announce f<>$"),
                           "This line never runs")

    def test_roll_down_without_by(self):
        self.assertWarning(lecture("roll i from 10 to 1 [", "    announce i$", "]"), "runs 0 times")

    def test_may_still_be_empty(self):
        self.assertWarning(lecture("marks x$", "test present [", "    x := 1$", "]", "announce x$"),
                           "`x` may still be empty here")


class TestReturnPaths(SemanticTest):
    def test_test_with_otherwise_answering_on_both_sides(self):
        program = ("text remark<marks s> [\n    test s ?>= 80 [ answer `A`$ ]\n"
                   "    otherwise [ answer `B`$ ]\n]\n" + lecture("announce remark<90>$"))
        self.assertEqual(self.errors_of(program), [])

    def test_retests_need_every_branch_to_answer(self):
        program = ("marks f<marks s> [\n    test s ?> 1 [ answer 1$ ] retest s ?> 0 [ announce 0$ ]\n"
                   "    otherwise [ answer 2$ ]\n]\n" + lecture("announce f<1>$"))
        self.assertOneError(program, "does not answer on every path")

    def test_quiz_with_others_answering(self):
        program = ("marks f<marks s> [\n    quiz s [\n        option 1 => [ answer 1$ ]\n"
                   "        others => [ answer 0$ ]\n    ]\n]\n" + lecture("announce f<1>$"))
        self.assertEqual(self.errors_of(program), [])

    def test_free_function_and_lecture_need_no_answer(self):
        program = "free hi<> [\n    announce 1$\n]\nmarks lecture<> [\n    hi<>$\n]"
        self.assertEqual(self.errors_of(program), [])


class TestFunctions(SemanticTest):
    def test_recursion_is_allowed(self):
        program = ("marks fact<marks n> [\n    test n ?<= 1 [ answer 1$ ]\n"
                   "    answer n ** fact<n -- 1>$\n]\n" + lecture("announce fact<5>$"))
        self.assertEqual(self.errors_of(program), [])

    def test_a_call_to_itself_only_is_never_called(self):
        program = ("marks fact<marks n> [\n    test n ?<= 1 [ answer 1$ ]\n"
                   "    answer n ** fact<n -- 1>$\n]\n" + lecture())
        self.assertWarning(program, "Function `fact` is never called")

    def test_forward_call_is_rejected(self):
        program = ("marks first<> [\n    answer second<>$\n]\nmarks second<> [\n    answer 2$\n]\n"
                   + lecture("announce first<> ++ second<>$"))
        self.assertOneError(program, "`second` is written further down (line 4)")


class TestEmptyVariables(SemanticTest):
    def test_given_in_test_and_otherwise(self):
        program = lecture("marks x$", "test present [", "    x := 1$", "] otherwise [", "    x := 2$", "]",
                          "announce x$")
        self.assertEqual(self.errors_of(program) + self.warnings_of(program), [])

    def test_given_in_every_retest_and_otherwise(self):
        program = lecture("marks x$", "test present [ x := 1$ ] retest absent [ x := 2$ ]",
                          "otherwise [ x := 3$ ]", "announce x$")
        self.assertEqual(self.warnings_of(program), [])

    def test_given_only_inside_a_loop(self):
        self.assertWarning(lecture("marks x$", "revise 2 times [", "    x := 1$", "]", "announce x$"),
                           "may still be empty here")

    def test_homework_body_always_runs_once(self):
        program = lecture("marks x$", "homework [", "    x := 1$", "] study absent$", "announce x$")
        self.assertEqual(self.warnings_of(program), [])

    def test_branch_that_answers_does_not_count(self):
        program = lecture("marks x$", "test present [", "    x := 1$", "] otherwise [", "    answer 1$",
                          "]", "announce x$")
        self.assertEqual(self.warnings_of(program), [])

    def test_compare_with_empty_is_allowed(self):
        self.assertEqual(self.errors_of(lecture("text t$", "test t ?= empty [ t := `a`$ ]")), [])


class TestNoFloods(SemanticTest):
    def test_one_undeclared_name_used_three_times_is_one_error(self):
        errors = self.errors_of(lecture("announce y$", "y := 2$", "announce y ++ 1$"))
        self.assertEqual(len(errors), 1)

    def test_error_type_is_not_reported_again(self):
        # y is not declared: y ++ 1, then & and := do not add more errors
        self.assertOneError(lecture("text t := `a`$", "t := y ++ 1 ** 2$", "announce t$"),
                            "not enrolled")

    def test_one_empty_variable_is_reported_once(self):
        self.assertOneError(lecture("marks x$", "announce x$", "announce x$"), "is empty")


class TestTypesOnExpressions(unittest.TestCase):
    """The types (and constant values) written on the nodes: the SDT."""

    def value_of(self, expression, declarations=""):
        result, tree = analyze(lecture(*(declarations.split("|") if declarations else []),
                                       f"announce {expression}$"))
        output = [s for s in tree.items[-1].body if isinstance(s, Output)][0]
        return output.value

    def test_divide_gives_decimal(self):
        node = self.value_of("7 // 2")
        self.assertEqual((node.attr_type, node.attr_value), ("decimal", 3.5))

    def test_add_marks_gives_marks(self):
        node = self.value_of("3 ++ 4")
        self.assertEqual((node.attr_type, node.attr_value), ("marks", 7))
        self.assertEqual(attribute_text(node), "marks = 7")

    def test_join_gives_text(self):
        node = self.value_of("`a` & 5")
        self.assertEqual((node.attr_type, node.attr_value), ("text", "a5"))

    def test_comparison_gives_status(self):
        node = self.value_of("x ?> 3", "marks x := ask`?`$")
        self.assertEqual((node.attr_type, node.attr_value), ("status", None))   # x is not a constant
        self.assertEqual((node.left.attr_type, node.right.attr_type), ("marks", "marks"))

    def test_power_and_decimal_mix(self):
        self.assertEqual(self.value_of("2 ^^ 3").attr_type, "marks")
        self.assertEqual(self.value_of("2 ++ 0.5").attr_type, "decimal")

    def test_rule_constant_is_folded(self):
        node = self.value_of("PASS ** 2", "rule marks PASS := 50$")
        self.assertEqual(attribute_text(node), "marks = 100")

    def test_ask_inherits_the_type_of_its_variable(self):
        _, tree = analyze(lecture("decimal d := ask$", "announce d$"))
        declaration = [s for s in tree.items[-1].body if isinstance(s, VarDecl)][0]
        self.assertEqual(declaration.value.attr_type, "decimal")

    def test_type_trace_lists_inner_parts_first(self):
        result, tree = analyze(lecture("announce 1 ++ 2 ** 3$"))
        self.assertEqual([step.expression for step in result.type_trace],
                         ["1", "2", "3", "2 ** 3", "1 ++ 2 ** 3", "0"])
        self.assertEqual(expr_text(tree.items[-1].body[0].value), "1 ++ 2 ** 3")

    def test_sdt_rules_say_synthesized_and_inherited(self):
        kinds = " ".join(rule[3] for rule in SDT_RULES)
        self.assertIn("synthesized", kinds)
        self.assertIn("inherited", kinds)


class TestRobustness(unittest.TestCase):
    def test_500_changed_programs_never_crash(self):
        """Delete, swap or duplicate tokens of the samples. Errors are fine,
        exceptions are not. The analyzer also runs on the broken trees."""
        generator = random.Random(2026)            # the same changes every run
        programs = [source for _, source in samples()]
        for number in range(500):
            source = generator.choice(programs)
            tokens = Lexer(ErrorHandler(source)).run(source)
            body, eof = tokens[:-1], tokens[-1:]
            for _ in range(generator.randint(1, 3)):
                i = generator.randrange(len(body))
                change = generator.choice(["delete", "swap", "duplicate"])
                if change == "delete":
                    del body[i]
                elif change == "swap" and i + 1 < len(body):
                    body[i], body[i + 1] = body[i + 1], body[i]
                else:
                    body.insert(i, body[i])
            with self.subTest(number=number):
                errors = ErrorHandler(source)
                tree = Parser(errors).run(body + eof)
                SemanticAnalyzer(errors).run(tree)                 # the normal way
                SemanticAnalyzer(ErrorHandler(source)).run(tree)   # forced, on any tree


if __name__ == "__main__":
    unittest.main()
