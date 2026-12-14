// Package main is a fixture.
package main

import "fmt"

/*
 * Block comment
 */
func main() {
	s := "not // a comment"
	fmt.Println(s) // trailing comment
}
