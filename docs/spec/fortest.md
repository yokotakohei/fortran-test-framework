# fortest の仕様

> 再設計の指示書(`fortest_redesign.md`)の第 4 章を、そのまま写したものである。
>
> - 番号(`RESULT-1` など)は、テストと対応させる。振り直さず、やめた項目の番号は再利用しない。
> - 「第 6.x 節」は [`docs/design.md`](../design.md) を指す。
> - 「第 8 章」と、不具合の番号 A1 から A7、B1 から B8 は、指示書を指す。
> - まだ実装していない項目を含む。

`docs/spec/` に写し、番号をテストに対応させる。番号は振り直さず、やめた項目の番号は再利用しない。

### 4.1 テストの書き方

```fortran
!> Tests of the error module.
module test_error
    use fortest_assertions, only : assert_equal, assert_true
    use my_error, only : error_type
    implicit none

contains

    !> ERROR-3 A new status is success.
    subroutine test_initial_status()
        type(error_type) :: status

        call assert_true(status%ok(), "ok")
        call assert_equal(status%code, 0, "code")
    end subroutine


    !> TABLE-7 Nested components are copied.
    !@x_fail compiler=ifx: the inner component is lost in ifx 2026.3
    subroutine test_nested_copy()
        ...
    end subroutine


    !> DIVIDE-2 Division by zero stops the program.
    !@error_stop code=3
    subroutine test_zero_division()
        call divide(1, 0)
    end subroutine
end module
```

### 4.2 検出(DISCOVER)

- **DISCOVER-1** 対象のファイルは `test_*.f90` と `module_test_*.f90` である。指定したディレクトリの直下を探す。大文字と小文字は、ファイル名では区別する。
- **DISCOVER-2** モジュールの直下にある、`test_` で始まる引数のない `subroutine` をテストとする。Fortran の名前は大文字と小文字を区別しない。
- **DISCOVER-3** モジュール名はソースの `module` 文から取る。ファイル名と違っていてもよい。1 つのファイルに複数のモジュールがあってもよい。
- **DISCOVER-4** 内部手続き、`interface` の中の宣言、コメント、文字列の中にあるものは、テストとしない。
- **DISCOVER-5** 引数のある `test_*` の手続きは、テストとせずに警告を出す。警告にはファイル名と行番号を含める。
- **DISCOVER-6** 主プログラムのファイルは対象にしない。`program` という語がコメントや文字列にあるだけのファイルは、主プログラムとみなさない。
- **DISCOVER-7** 継続行(`&`)で書かれた宣言も正しく読む。
- **DISCOVER-8** 並び順は、ファイル名の順、ファイルの中では書かれた順とする。環境によって変わらない。
- **DISCOVER-9** テストが 1 つも見つからなければ、エラーとする。

### 4.3 指示のコメント(DIRECTIVE)

指示は、手続きの直前に連続するコメントの中に、`!@名前` で書く。

- **DIRECTIVE-1** `!@x_fail 理由`:失敗すると分かっているテスト。
- **DIRECTIVE-2** `!@skip 理由`:実行しないテスト。
- **DIRECTIVE-3** `!@error_stop`:`error stop` で終わることを期待するテスト。`code=整数` で終了コードを、`message="文字列"` で標準エラーに含まれる文字列を指定できる。
- **DIRECTIVE-4** `x_fail` と `skip` には理由が必須である。なければ生成をエラーにする。
- **DIRECTIVE-5** `x_fail` と `skip` には、条件 `compiler=gfortran` または `compiler=ifx` を付けられる。条件と理由は `: ` で区切る。条件に合わなければ、指示がないものとして扱う。判定は実行時に行い、生成されるファイルはコンパイラによらず同じにする。
- **DIRECTIVE-6** 不明な指示(綴りの誤りを含む)は、生成をエラーにする。黙って無視しない。
- **DIRECTIVE-7** `!>` のコメントの最初の行を、テストの説明として結果に表示する。なければ手続きの名前だけを表示する。
- **DIRECTIVE-8** 名前に `error_stop` を含む手続きは、指示がなくても `!@error_stop` があるものとして扱う(以前の版との互換)。

### 4.4 結果の判定(RESULT)

テスト 1 件の結果は、次のどれか 1 つになる。

| 結果 | 条件 | 全体の合否 |
|---|---|---|
| `PASS` | 最後まで実行され、1 つ以上の検査がすべて成功した | 成功 |
| `FAIL` | 失敗した検査がある、または検査を 1 つも実行しなかった | **失敗** |
| `ERROR` | 最後まで実行されなかった(異常終了、`stop`、時間切れ) | **失敗** |
| `X_FAIL` | `x_fail` のテストが、`FAIL` か `ERROR` に当たる状態になった | 成功 |
| `X_PASS` | `x_fail` のテストが、`PASS` に当たる状態になった | **失敗** |
| `SKIP` | 実行しなかった | 成功 |

- **RESULT-1** 1 つのテストに複数の検査があるとき、1 つでも失敗すれば `FAIL` とする。失敗の順番によらない(A1)。
- **RESULT-2** 検査が失敗しても、テストの残りは続ける。失敗した検査はすべて表示する。
- **RESULT-3** 検査を 1 つも実行せずに終わったテストは `FAIL` とし、その旨を表示する(A7)。
- **RESULT-4** 途中で終わったテストは、それまでの検査の結果によらず `ERROR` とする。終了コードが 0 の `stop` も含む(A2、A3)。
- **RESULT-5** あるテストが異常終了しても、残りのテストはすべて実行する。
- **RESULT-6** `X_PASS` は全体を失敗にする。直ったのに指示を外し忘れることを防ぐためである。
- **RESULT-7** `X_FAIL` と `SKIP` の理由を表示する。
- **RESULT-8** `error_stop` のテストは、途中で終わり、かつ失敗した検査がなければ `PASS` とする。最後まで実行されたら `FAIL` とする。検査が 1 つもなくてよい。
- **RESULT-9** `error_stop` に `code` や `message` があれば、それとも一致したときだけ `PASS` とする。
- **RESULT-10** `error_stop` のテストが、終了コード 0 の `stop`、時間切れ、シグナル(セグメンテーション違反など)で終わったときは `ERROR` とする(A4)。
- **RESULT-11** 手続きの中から `call skip_test("理由")` で `SKIP` にできる。すでに失敗した検査があれば `FAIL` を優先する。呼んだ後は、手続きが自分で `return` する。

`error stop` と、存在しないファイルを開いたときの実行時エラーは、どちらも 0 以外で終わり、値もコンパイラで異なる(第 6.3 節)。
`code` も `message` もない `error_stop` では、この 2 つを区別できない。README に、`code` か `message` を付けることを勧めると書く。

### 4.5 検査の手続き(ASSERT)

引数の並びと名前は、いまと同じにする(`actual, expected, test_name, tol`)。

- **ASSERT-1** `assert_equal` は、`int8`、`int16`、`int32`、`int64`、`real32`、`real64`、`complex(real32)`、`complex(real64)`、`logical`、`character` のスカラーを比べる。
- **ASSERT-2** `assert_array_equal` は、同じ型(`logical` を加える)の 1 次元配列を比べる。
- **ASSERT-3** 大きさの異なる配列は失敗とし、両方の大きさを表示する。大きさ 0 どうしは成功とする。
- **ASSERT-4** 実数は、`abs(actual - expected) <= max(tol, rtol * abs(expected))` なら一致とする。等号を含む(B1)。
- **ASSERT-5** `tol` も `rtol` も省略したときは、いまと同じ絶対誤差とする(`real64` は 1e-12、`real32` はいまの既定値)。`rtol` だけを指定したときは、`tol` を 0 とする。
- **ASSERT-6** 一方または両方が NaN なら、失敗とする。配列と複素数でも同じ(A5)。
- **ASSERT-7** 同じ符号の無限大どうしは一致とする。無限大と有限の値は、許容誤差によらず失敗とする(B2)。
- **ASSERT-8** 複素数は、実部と虚部のそれぞれに ASSERT-4 を適用する。
- **ASSERT-9** 文字は、長さも含めて比べる。末尾の空白が違えば失敗とし、空白の違いが分かるように引用符と長さを表示する(A6)。
- **ASSERT-10** 配列が一致しないときは、最初の不一致の添字と値、不一致の個数を表示する。
- **ASSERT-11** 実数は、値を区別できる桁数で表示する。
- **ASSERT-12** `assert_nan(actual, test_name)` は、NaN のときだけ成功する。スカラーの `real32` と `real64` を受ける。
- **ASSERT-13** `assert_true` と `assert_false` は、いまと同じ。
- **ASSERT-14** 負の `tol` や `rtol`、NaN の許容誤差は、検査を失敗とし、その旨を表示する。

### 4.6 生成(GENERATE)

- **GENERATE-1** `fortest generate <ディレクトリ>` は、そのディレクトリのすべてのテストを呼ぶ主プログラムを 1 つ、`<ディレクトリ>/fortest_main.f90` に書く。
- **GENERATE-2** 同じ入力からは、常に同じ内容を生成する。日時、絶対パス、fortest の版、環境による改行の違いを含めない。
- **GENERATE-3** 内容が変わらなければ、ファイルを書き換えない(再コンパイルを避けるため)。
- **GENERATE-4** `--check` を付けると、書かずに、いまのファイルと一致するかを調べる。異なるか、なければ終了コード 1 を返す。
- **GENERATE-5** 既存の `fortest_main.f90` が fortest の生成したものでなければ、上書きせずにエラーにする。先頭の行の目印で判断する。
- **GENERATE-6** 異なるモジュールに同じ名前のテストがあっても、正しく呼び分ける。
- **GENERATE-7** 生成したコードは Fortran 2018 に従い、1 行は 132 文字以内、継続行は規格の上限以内とする。テストが 1,000 件あってもコンパイルできる。
- **GENERATE-8** 生成したファイルがあれば、Python がなくても、ビルドしてテストを実行できる。

### 4.7 実行(RUN)

テストの主プログラム(生成したもの)の振る舞い。

- **RUN-1** 終了コードは、全体が成功なら 0、失敗なら 1、使い方の誤りや内部のエラーなら 2 とする。
- **RUN-2** 最後に、結果ごとの件数を表示する。合計は、選ばれたテストの数と必ず一致する。
- **RUN-3** `--filter 文字列` は、`モジュール名.手続き名` に文字列を含むテストだけを実行する。該当がなければ終了コード 2 とする。
- **RUN-4** `--list` は、テストの名前を表示し、実行しない。
- **RUN-5** `--no-isolation` は、子プロセスを使わず、1 つのプロセスで実行する。デバッガで使うためである。異常終了を検出できないことを、最初に表示する。`error_stop` のテストは、理由を表示してスキップする。
- **RUN-6** 不明な引数は、終了コード 2 とする。
- **RUN-7** 環境変数 `NO_COLOR` が設定されているか、`--no-color` があれば、色を付けない。
- **RUN-8** `--report <ファイル>` は、すべての結果を機械が読める形で書く。形式は第 6.4 節。
- **RUN-9** 実行に使う一時ファイルは、正常に終わっても失敗しても残さない。同じディレクトリで同時に実行しても、互いに影響しない。
- **RUN-10** 実行ファイルのパスに空白があっても動く。

### 4.8 `fortest` コマンド(COMMAND)

- **COMMAND-1** `fortest [ディレクトリ]` は、生成、ビルド、実行を続けて行う。省略すると `test` を対象にする。
- **COMMAND-2** ビルドと実行は、見つかったビルドシステムの標準のコマンドに任せる。fortest はコンパイラを直接呼ばない。

  | 見つかるもの | 実行するもの |
  |---|---|
  | `fpm.toml` | `fpm test fortest_main -- <引数>` |
  | `CMakeLists.txt` | `cmake --build <ビルドディレクトリ>` の後に `ctest` |

- **COMMAND-3** ビルドに失敗したら、その出力を表示し、0 以外で終わる。前回ビルドしたものを実行しない。
- **COMMAND-4** ビルドシステムが見つからなければ、`fortest generate` を使う方法を示し、終了コード 2 とする。
- **COMMAND-5** `--compiler` と `--flag` を fpm に渡す。CMake では使えないことを示して、終了コード 2 とする(構成の時点で決まるため)。
- **COMMAND-6** `--timeout 秒` を過ぎたら、子プロセスを含めて止め、実行中だったテストの名前を示して失敗とする。既定は 300 秒で、ビルドの時間は含めない。
- **COMMAND-7** 終了コードは RUN-1 と同じにする。

### 4.9 互換性(COMPAT)

- **COMPAT-1** モジュール名 `fortest_assertions`、fpm のパッケージ名 `fortest-assertions`、CMake の別名 `fortest::assertions` を変えない。
- **COMPAT-2** `assert_equal`、`assert_array_equal`、`assert_true`、`assert_false`、`print_summary`、`reset_stats` を、いまの引数で呼べる。
- **COMPAT-3** テストのファイルを書き換えずに、新しい `fortest` で実行できる。結果が変わるのは、第 8 章に挙げた場合だけとする。
