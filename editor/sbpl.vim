if exists("b:current_syntax")
  finish
endif

syntax iskeyword @,48-57,_,&,?,!,$,(,),@-@,.,+,-,/,*

syntax keyword SBPLKeywords if then elif else while do break continue
syntax keyword SBPLKeywords func functype typealias return struct include define declare let var end in
syntax keyword SBPLStdOps print swap dup drop over reach argc argv envp ?? !! ()
syntax match SBPLStdOps /\<__syscall[0-6]__\>/
syntax keyword SBPLOperator b+ b- b* b/ c+ c- c* c/ c*s
syntax match SBPLOperator #\S\@<![+*/%=!<>&|^~-]\{1,2}\ze\%(\s\|;\|$\)#
syntax match SBPLOperator /\<b\%(!=\|=\|[<>]=\=\)/
syntax keyword SBPLConstant true false NULL STDIN STDOUT STDERR
syntax match SBPLConstant /\<SYS_[A-Z0-9_]\+\>/

syntax keyword SBPLTypeNames int8 int16 int32 int64 uint8 uint16 uint32 uint64
syntax keyword SBPLTypeNames float64 char ptr string bool any
syntax keyword SBPLTypeNames sizeof(int8) sizeof(int16) sizeof(int32) sizeof(int64)
syntax keyword SBPLTypeNames sizeof(uint8) sizeof(uint16) sizeof(uint32) sizeof(uint64)
syntax keyword SBPLTypeNames sizeof(float64) sizeof(ptr) sizeof(char)
syntax match SBPLTypeNames #\<\%(\%(ptr@\)\+\|sizeof@\)[[:alpha:]_][[:alnum:]_&?!$()+/*@-]*\>#
syntax match SBPLTypeNames #[^[:space:]@]\@1<=@[[:alpha:]_][[:alnum:]_&?!$()+/*@-]*\>#

syntax match SBPLCommentLine /;.*/

syntax region SBPLStringLit start=/"/ skip=/\\./ end=/"/
syntax region SBPLCharLit   start=/'/ skip=/\\./ end=/'/

syntax match SBPLEscapes display contained containedin=SBPLStringLit /\\\%([ntr0\\"]\|x\x\x\)/
syntax match SBPLEscapes display contained containedin=SBPLCharLit /\\[ntr0\\']/

syntax match SBPLNumber /\<-\=0x\x\+\>/
syntax match SBPLNumber /\<-\=\d\+\%(\.\d\+\)\=\%([eE][+-]\=\d\+\)\=\>/

highlight default link SBPLKeywords Keyword
highlight default SBPLStdOps ctermfg=Yellow guifg=#dccd79
highlight default link SBPLOperator Operator
highlight default link SBPLConstant Constant
highlight default link SBPLCommentLine Comment
highlight default link SBPLStringLit String
highlight default link SBPLCharLit Character
highlight default link SBPLEscapes SpecialChar
highlight default link SBPLNumber Number
highlight default SBPLTypeNames ctermfg=Cyan guifg=#36bcb0

let b:current_syntax = "sbpl"
