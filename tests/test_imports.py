def test_console_cli_has_commands():
    from ytsc.cli import build_parser
    parser=build_parser()
    assert parser.prog=='ytsc'
    assert any(a.dest=='command' for a in parser._actions)
