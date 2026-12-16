# Maven is the real build. `offline-test` is for machines that cannot reach Maven Central: it
# compiles everything except the Spring Boot bootstrap (BlogApplication, config/) with plain javac
# and runs the full test suite against Debian/Ubuntu's Spring 4.3 jars. Install those with:
#   apt-get install junit5 libh2-java libspring-{web-servlet,jdbc,transaction,test}-java \
#       libjackson2-databind-java libhibernate-validator-java libtomcat9-java libcglib-java
# Spring 4.3 predates the javax -> jakarta rename, so the sources are copied and that one package
# prefix is rewritten in the copy. (@NotBlank only became standard later; Hibernate's is the same.)
JARS ?= /usr/share/java
OUT  := target/offline

empty :=
space := $(empty) $(empty)
CP := $(subst $(space),:,$(foreach jar,\
	spring3-core spring3-beans spring3-context spring3-aop spring3-expression spring3-web \
	spring3-web.servlet spring3-jdbc spring3-transaction spring3-test cglib asm aopalliance h2 \
	jackson-core jackson-databind jackson-annotations \
	hibernate-validator geronimo-validation-1.1-spec classmate jboss-logging \
	tomcat9-servlet-api tomcat9-el-api tomcat9-jasper-el tomcat9-juli commons-logging \
	junit-platform-console-standalone,$(JARS)/$(jar).jar))

.PHONY: run test package offline-test clean

run:
	mvn spring-boot:run

test:
	mvn test

package:
	mvn package

offline-test:
	rm -rf $(OUT) && mkdir -p $(OUT)/src $(OUT)/classes
	cp -r src/main/java src/test/java $(OUT)/src/
	rm -r $(OUT)/src/java/dev/csprojects/blog/config $(OUT)/src/java/dev/csprojects/blog/BlogApplication.java
	cp offline/dev/csprojects/blog/TestApp.java $(OUT)/src/java/dev/csprojects/blog/
	find $(OUT)/src -name '*.java' -exec sed -i \
		-e 's/jakarta\.validation\.constraints\.NotBlank/org.hibernate.validator.constraints.NotBlank/' \
		-e 's/jakarta\.validation/javax.validation/' {} +
	javac -parameters -encoding UTF-8 --release 21 -nowarn -cp $(CP) -d $(OUT)/classes $$(find $(OUT)/src -name '*.java')
	java --add-opens java.base/java.lang=ALL-UNNAMED -cp $(OUT)/classes:$(CP) \
		org.junit.platform.console.ConsoleLauncher execute --scan-classpath $(OUT)/classes --disable-banner

clean:
	rm -rf target
