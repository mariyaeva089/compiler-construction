	.att_syntax
	.file	"program.cm"
	.text
	.p2align	4                               # -- Begin function fact
	.type	fact,@function
fact:                                   # @fact
	.cfi_startproc
# %bb.0:                                # %entry
	pushq	%rax
	.cfi_def_cfa_offset 16
	movl	%edi, 4(%rsp)
	cmpl	$1, 4(%rsp)
	setle	%al
	andb	$1, %al
	movzbl	%al, %eax
	cmpl	$0, %eax
	je	.LBB0_2
# %bb.1:                                # %L1
	movl	$1, %eax
	popq	%rcx
	.cfi_def_cfa_offset 8
	retq
.LBB0_2:                                # %L2
	.cfi_def_cfa_offset 16
	movl	4(%rsp), %eax
	movl	%eax, (%rsp)                    # 4-byte Spill
	movl	4(%rsp), %edi
	subl	$1, %edi
	callq	fact
	movl	%eax, %ecx
	movl	(%rsp), %eax                    # 4-byte Reload
	imull	%ecx, %eax
	popq	%rcx
	.cfi_def_cfa_offset 8
	retq
.Lfunc_end0:
	.size	fact, .Lfunc_end0-fact
	.cfi_endproc
                                        # -- End function
	.globl	main                            # -- Begin function main
	.p2align	4
	.type	main,@function
main:                                   # @main
	.cfi_startproc
# %bb.0:                                # %entry
	subq	$24, %rsp
	.cfi_def_cfa_offset 32
	movl	$0, 20(%rsp)
	movl	$1, 16(%rsp)
.LBB1_1:                                # %L1
                                        # =>This Inner Loop Header: Depth=1
	cmpl	$5, 16(%rsp)
	setle	%al
	andb	$1, %al
	movzbl	%al, %eax
	cmpl	$0, %eax
	je	.LBB1_4
# %bb.2:                                # %L2
                                        #   in Loop: Header=BB1_1 Depth=1
	movl	20(%rsp), %eax
	movl	%eax, 12(%rsp)                  # 4-byte Spill
	movl	16(%rsp), %edi
	callq	fact
	movl	%eax, %ecx
	movl	12(%rsp), %eax                  # 4-byte Reload
	addl	%ecx, %eax
	movl	%eax, 20(%rsp)
# %bb.3:                                # %L3
                                        #   in Loop: Header=BB1_1 Depth=1
	movl	16(%rsp), %eax
	addl	$1, %eax
	movl	%eax, 16(%rsp)
	jmp	.LBB1_1
.LBB1_4:                                # %L4
	cmpl	$153, 20(%rsp)
	setne	%al
	andb	$1, %al
	movzbl	%al, %eax
	cmpl	$0, %eax
	je	.LBB1_6
# %bb.5:                                # %L5
	movl	$1, %eax
	addq	$24, %rsp
	.cfi_def_cfa_offset 8
	retq
.LBB1_6:                                # %L6
	.cfi_def_cfa_offset 32
	xorl	%eax, %eax
	addq	$24, %rsp
	.cfi_def_cfa_offset 8
	retq
.Lfunc_end1:
	.size	main, .Lfunc_end1-main
	.cfi_endproc
                                        # -- End function
	.section	".note.GNU-stack","",@progbits
